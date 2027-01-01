"""What's kept about an employer, and what one person sees of it.

Notes from public pages are shared, so an employer is read up on once for everyone. What somebody
adds themselves, a link, a file or a few words of their own, stays theirs.
"""

import re
import uuid
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import Employer, EmployerNote, EmployerSource, StruckNote
from landswell.documents.redact import redact
from landswell.employers.names import key_for, shown_host
from landswell.employers.notes import TOPICS, is_the_same, mark_of
from landswell.employers.read_up import Reading, Source
from landswell.letters.stories import is_private
from landswell.letters.text import sentences_of
from landswell.llm.grounding import Line
from landswell.sources.text import guess_language

# After so long, what's new isn't new any more.
FRESH_FOR = timedelta(days=90)
# Reading takes less time than this. What has been quiet for longer ended with its server.
QUIET = timedelta(minutes=3)
MOST_OWN_SOURCES = 12
MOST_OWN_WORDS = 4_000
OWN_NOTES = "Your own notes"
_SAYS_I = re.compile(r"\b(?:I|me|my|we|us|our)\b", re.IGNORECASE)


@dataclass(frozen=True)
class KnownNote:
    note: EmployerNote
    source: EmployerSource
    struck: bool = False


@dataclass(frozen=True)
class Known:
    """An employer as one person sees it."""

    key: str
    name: str
    employer: Employer | None = None
    sources: tuple[EmployerSource, ...] = ()
    notes: tuple[KnownNote, ...] = ()

    @property
    def own_words(self) -> str:
        return next((each.plain_text or "" for each in self.sources if each.kind == "own"), "")

    @property
    def is_being_read(self) -> bool:
        return self.employer is not None and is_busy(self.employer)

    @property
    def lines(self) -> tuple[Line, ...]:
        """What a letter may say about them, each line with the place it's from. Notes that the
        person crossed out aren't among them."""
        return (*self.own_lines, *(line for line, _ in self.from_notes))

    @property
    def own_lines(self) -> tuple[Line, ...]:
        """Their own words, sentence by sentence. What's between them and the employer, such as
        pay, is for nobody else."""
        said = [line.strip() for line in redact(self.own_words.splitlines()) if line.strip()]
        sentences = [sentence for line in said for sentence in sentences_of(line)]
        return tuple(Line(each, OWN_NOTES) for each in sentences if not is_private(each))

    @property
    def about_them_and_me(self) -> tuple[Line, ...]:
        """Their own words that say something about themselves: "I met two of them at a fair." """
        return tuple(line for line in self.own_lines if _SAYS_I.search(line.text))

    @property
    def from_notes(self) -> list[tuple[Line, KnownNote]]:
        return [
            (Line(each.note.says, label_of(each.source)), each)
            for each in self.notes
            # What a register says is for the person, and no news to the employer.
            if not each.struck and each.source.kind != "register"
        ]

    @property
    def backing(self) -> tuple[Line, ...]:
        """All of it, with the words that the notes rest on and the pages that the person brought
        along. A sentence about the employer holds when it says the same as any of these."""
        found = list(self.lines)
        texts = [(each.note.quote or "", line.where) for line, each in self.from_notes]
        for source in self.sources:
            if source.kind in ("link", "file"):
                lines = (source.plain_text or "").splitlines()
                texts += [(each, label_of(source)) for line in lines for each in sentences_of(line)]
        found += [
            Line(text, where)
            for text, where in texts
            if text.strip() and guess_language(text) in (None, "en")
        ]
        return tuple(dict.fromkeys(found))


def label_of(source: EmployerSource | Source) -> str:
    """Where a note is from, as it stands beside a sentence."""
    if source.kind == "wikipedia":
        return "From Wikipedia"
    if source.kind == "register":
        return "From the business register"
    return f"From {source.title if source.kind == 'file' else shown_host(source.url or '')}"


def is_busy(employer: Employer) -> bool:
    since = employer.reading_since
    return since is not None and datetime.now(UTC) - since < QUIET


def is_fresh(employer: Employer | None) -> bool:
    read_at = employer and employer.read_at
    return read_at is not None and datetime.now(UTC) - read_at < FRESH_FOR


async def read_known(session: AsyncSession, user_id: uuid.UUID, name: str) -> Known:
    """What someone has about the employer with this name."""
    key = key_for(name)
    if (employer := await session.get(Employer, key)) is None:
        return Known(key, name)
    rows = await session.scalars(
        select(EmployerSource)
        .where(
            EmployerSource.employer_key == key,
            or_(EmployerSource.user_id.is_(None), EmployerSource.user_id == user_id),
        )
        .order_by(EmployerSource.read_at, EmployerSource.id)
    )
    sources = {source.id: source for source in rows}
    notes = await session.scalars(
        select(EmployerNote)
        .where(EmployerNote.source_id.in_(sources))
        .order_by(EmployerNote.position, EmployerNote.id)
    )
    struck = set(
        await session.scalars(
            select(StruckNote.said).where(
                StruckNote.user_id == user_id, StruckNote.employer_key == key
            )
        )
    )
    known = [
        KnownNote(note, sources[note.source_id], mark_of(note.says, note.quote) in struck)
        for note in notes
    ]
    # What they've added themselves comes first, and then by what it's about.
    known.sort(key=lambda each: (each.source.user_id is None, TOPICS.index(each.note.about)))  # type: ignore[arg-type]
    return Known(key, employer.name, employer, tuple(sources.values()), tuple(_once(known)))


def _once(known: Iterable[KnownNote]) -> list[KnownNote]:
    """Somebody can add an article that the search has found as well."""
    kept: list[KnownNote] = []
    for each in known:
        if not any(is_the_same(each.note.says, other.note.says) for other in kept):
            kept.append(each)
    return kept


# Writing


async def enter(session: AsyncSession, name: str) -> Employer:
    """Their row, made when there's none."""
    key = key_for(name)
    await session.execute(
        insert(Employer).values(key=key, name=name).on_conflict_do_nothing(index_elements=["key"])
    )
    return await session.get_one(Employer, key)


async def keep(session: AsyncSession, key: str, reading: Reading) -> None:
    """Puts what was read in the place of what was read before. When no model had time, there's
    nothing to put there, and what's old is still true."""
    employer = await session.get_one(Employer, key, with_for_update=True)
    employer.reading_since = None
    employer.problem = reading.problem
    employer.website = reading.website or employer.website
    employer.registered = asdict(reading.registered) if reading.registered else employer.registered
    if reading.problem and employer.read_at:
        return
    if not reading.problem:
        employer.read_at = datetime.now(UTC)
    await session.execute(
        delete(EmployerSource).where(
            EmployerSource.employer_key == key, EmployerSource.user_id.is_(None)
        )
    )
    await add_sources(session, key, reading.sources)


async def add_sources(
    session: AsyncSession, key: str, sources: Iterable[Source], user_id: uuid.UUID | None = None
) -> None:
    """`user_id` is for what someone adds for themselves. Its text stays with it, because a
    letter may say more of it than the notes do."""
    for source in sources:
        row = EmployerSource(
            employer_key=key, user_id=user_id, kind=source.kind, url=source.url or None,
            title=source.title or None, published_on=source.published_on,
            plain_text=source.text if user_id else None,
        )  # fmt: skip
        session.add(row)
        await session.flush()
        session.add_all(
            EmployerNote(
                source_id=row.id, about=note.about, says=note.says, quote=note.quote, position=at
            )
            for at, note in enumerate(source.notes)
        )


async def say_yourself(session: AsyncSession, user_id: uuid.UUID, name: str, words: str) -> None:
    """One text for each employer. An empty one takes it away."""
    employer = await enter(session, name)
    row = await session.scalar(
        select(EmployerSource).where(
            EmployerSource.employer_key == employer.key,
            EmployerSource.user_id == user_id,
            EmployerSource.kind == "own",
        )
    )
    if not words.strip():
        if row is not None:
            await session.delete(row)
    elif row is None:
        session.add(
            EmployerSource(
                employer_key=employer.key, user_id=user_id, kind="own", plain_text=words.strip()
            )
        )
    else:
        row.plain_text, row.read_at = words.strip(), datetime.now(UTC)


async def own_source(
    session: AsyncSession, user_id: uuid.UUID, key: str, source_id: uuid.UUID
) -> EmployerSource | None:
    return await session.scalar(
        select(EmployerSource).where(
            EmployerSource.id == source_id,
            EmployerSource.employer_key == key,
            EmployerSource.user_id == user_id,
        )
    )


async def name_of_mine(session: AsyncSession, user_id: uuid.UUID, key: str) -> str | None:
    """The name of an employer whose ads are gone, when this person has added something."""
    return await session.scalar(
        select(Employer.name)
        .join(EmployerSource, EmployerSource.employer_key == Employer.key)
        .where(Employer.key == key, EmployerSource.user_id == user_id)
        .limit(1)
    )


async def strike(
    session: AsyncSession, user_id: uuid.UUID, known: Known, note_id: uuid.UUID, *, out: bool
) -> bool:
    """Cross a note out, or bring it back. Returns whether there's such a note."""
    note = next((each.note for each in known.notes if each.note.id == note_id), None)
    if note is None:
        return False
    row = {
        "user_id": user_id,
        "employer_key": known.key,
        "said": mark_of(note.says, note.quote),
    }
    if out:
        await session.execute(insert(StruckNote).values(row).on_conflict_do_nothing())
    else:
        await session.execute(
            delete(StruckNote).where(*(getattr(StruckNote, k) == v for k, v in row.items()))
        )
    return True
