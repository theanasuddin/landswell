"""Reading up on an employer: when someone presses the button, behind the scenes when somebody has
saved a job there, and when they add a link or a file of their own."""

import uuid
from collections import Counter
from dataclasses import asdict, replace
from datetime import UTC, datetime

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.ads.files import Drawn, open_files
from landswell.core.config import Settings
from landswell.core.live import Live, Tell
from landswell.core.outside import Outside
from landswell.core.steps import Steps
from landswell.db.models import (
    IS_SITE,
    Company,
    Employer,
    EmployerSource,
    Job,
)
from landswell.db.usage import give_back, use_one
from landswell.demo import DEMO_PERSON
from landswell.documents.extract import UnreadableFile
from landswell.documents.redact import redact
from landswell.employers import store
from landswell.employers.names import key_for, shown_host
from landswell.employers.pages import read_web_page
from landswell.employers.read_up import Hints, Reader, Reading, Source
from landswell.jobs.visible import visible_to
from landswell.letters.store import LimitReached
from landswell.llm.router import NoModelAvailable
from landswell.tasks.errors import TaskError

# How long someone who presses the button waits at most, and how long the scheduler does.
SECONDS, SECONDS_BEHIND = 75.0, 32.0
PAGES, PAGES_BEHIND = 5, 2
MOST_TITLES, MOST_ADDRESSES, MOST_TOWNS = 5, 6, 4
# What's read of a link or a file that someone adds.
MOST_TEXT = 12_000


class AlreadyReading(Exception):
    """Somebody has pressed the button a moment ago."""


class MadeUp(Exception):
    """The employers of the demo only exist there."""


class TooManySources(Exception):
    """One person has room for MOST_OWN_SOURCES on an employer."""


class NothingToRead(Exception):
    """There's no text in it. The message is for people."""


async def hints_for(session: AsyncSession, user_id: uuid.UUID, name: str) -> Hints:
    """What the ads that someone can see say about this employer."""
    key = key_for(name)
    rows = await session.execute(
        select(
            Job.company_name, Job.title, Job.cities, Job.countries, Job.url, Job.apply_url,
            Job.added_by, Company.website,
        )
        .outerjoin(Company, and_(Company.id == Job.company_id, ~IS_SITE))
        .where(visible_to(user_id))
        .order_by(Job.listed_at.desc())
    )  # fmt: skip
    jobs = [row for row in rows if key_for(row.company_name) == key]
    if jobs and all(row.added_by == DEMO_PERSON for row in jobs):
        raise MadeUp
    towns = Counter(town for row in jobs for town in row.cities)
    addresses = [each for row in jobs for each in (row.apply_url, row.url) if each]
    return Hints(
        name=name,
        countries=tuple(dict.fromkeys(country for row in jobs for country in row.countries)),
        towns=tuple(town for town, _ in towns.most_common(MOST_TOWNS)),
        titles=tuple(dict.fromkeys(row.title for row in jobs))[:MOST_TITLES],
        addresses=tuple(dict.fromkeys(addresses))[:MOST_ADDRESSES],
        website=next((row.website for row in jobs if row.website), None),
    )


async def begin(session: AsyncSession, user_id: uuid.UUID, name: str) -> Hints:
    """Get ready to read up on an employer for someone who waits for it. Commits."""
    hints = await hints_for(session, user_id, name)
    employer = await _taken(session, name)
    if not await use_one(session, user_id, "read_up"):
        await session.rollback()
        raise LimitReached("read_up")
    employer.steps = []
    await session.commit()
    return hints


async def _taken(session: AsyncSession, name: str) -> Employer:
    """Their row, for whoever reads now. Two people can press the button at once."""
    employer = await store.enter(session, name)
    await session.refresh(employer, with_for_update=True)
    if store.is_busy(employer):
        await session.rollback()
        raise AlreadyReading
    employer.reading_since, employer.problem = datetime.now(UTC), None
    return employer


def read_up(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    user_id: uuid.UUID,
    hints: Hints,
    outside: Outside,
    *,
    pages: int = PAGES,
    seconds: float = SECONDS,
) -> Live:
    """Does it, and tells of every step."""

    async def work(changed: Tell) -> None:
        reading = await _read(
            sessions, settings, hints, changed, outside, pages=pages, seconds=seconds
        )
        if reading.problem:
            async with sessions() as session:
                await give_back(session, user_id, "read_up")
                await session.commit()

    return Live(uuid.uuid4(), work)


async def _read(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    hints: Hints,
    changed: Tell,
    outside: Outside,
    *,
    pages: int,
    seconds: float,
) -> Reading:
    key = key_for(hints.name)

    async def tell(steps: object) -> None:
        async with sessions() as session:
            employer = await session.get_one(Employer, key)
            employer.steps = [asdict(step) for step in so_far.so_far]
            await session.commit()
        changed()

    so_far = Steps(tell)
    reader = Reader(
        sessions, settings, hints, so_far, outside=outside, most_pages=pages, seconds=seconds
    )
    try:
        reading = await reader.read()
    except Exception:
        # What it has found until now is worth keeping, and nobody should wait for the rest.
        if not reader.reading.came_to_something:
            reader.reading.problem = "Something went wrong on our side."
        async with sessions() as session:
            await store.keep(session, key, reader.reading)
            await session.commit()
        raise
    async with sessions() as session:
        await store.keep(session, key, reading)
        await session.commit()
    changed()
    return reading


# Behind the scenes


async def read_behind(
    sessions: async_sessionmaker[AsyncSession], settings: Settings, user_id: uuid.UUID, name: str
) -> str:
    """What the scheduler does."""
    async with sessions() as session:
        if store.is_fresh(await session.get(Employer, key_for(name))):
            return "nothing to do"
        try:
            hints = await hints_for(session, user_id, name)
            await _taken(session, name)
        except (AlreadyReading, MadeUp):
            return "nothing to do"
        await session.commit()
    async with Outside() as outside:
        reading = await _read(
            sessions, settings, hints, lambda: None, outside,
            pages=PAGES_BEHIND, seconds=SECONDS_BEHIND,
        )  # fmt: skip
    if reading.problem:
        raise TaskError("No model had time to read up on an employer.", retryable=True)
    return f"{len(reading.notes)} notes"


# What someone adds


async def add_link(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    user_id: uuid.UUID,
    name: str,
    address: str,
    outside: Outside,
) -> None:
    """Raises CannotOpen, NothingToRead and NoModelAvailable."""
    opened = await outside.open(address)
    page = read_web_page(opened)
    source = Source("link", opened.url, shown_host(opened.url))
    if page:
        source.title, source.text = page.title or source.title, page.text
        source.published_on = page.published_on
    else:
        source.text = _text_in(opened.content)
    await _add(sessions, settings, user_id, name, source)


async def add_file(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    user_id: uuid.UUID,
    name: str,
    file_name: str,
    content: bytes,
) -> None:
    await _add(sessions, settings, user_id, name, Source("file", "", file_name, _text_in(content)))


def _text_in(content: bytes) -> str:
    try:
        found = open_files([content])
    except UnreadableFile as exc:
        raise NothingToRead(str(exc)) from exc
    if isinstance(found, Drawn):
        raise NothingToRead("There's no text in it that we can read, only pictures.")
    return found.text


async def _add(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    user_id: uuid.UUID,
    name: str,
    source: Source,
) -> None:
    """Writes notes from it and keeps both, for this person alone."""
    source.text = "\n".join(redact(source.text[:MOST_TEXT].splitlines())).strip()
    if len(source.text.split()) < 20:
        raise NothingToRead("There's hardly any text in it.")
    async with sessions() as session:
        hints = await hints_for(session, user_id, name)
        known = await store.read_known(session, user_id, name)
        mine = [each for each in known.sources if each.user_id]
        again = [each for each in mine if _is_the_same(each, source)]
        if len(mine) - len(again) >= store.MOST_OWN_SOURCES:
            raise TooManySources
        if not await use_one(session, user_id, "read_up"):
            raise LimitReached("read_up")
        await session.commit()
    reader = Reader(sessions, settings, hints, Steps(), seconds=40.0)
    notes = await reader.read_these(replace(source))
    async with sessions() as session:
        if notes is None:
            await give_back(session, user_id, "read_up")
            await session.commit()
            raise NoModelAvailable(configured=True)
        source.notes = notes
        employer = await store.enter(session, name)
        for each in again:
            await session.delete(await session.merge(each))
        await store.add_sources(session, employer.key, [source], user_id)
        await session.commit()


def _is_the_same(there: EmployerSource, new: Source) -> bool:
    return there.kind == new.kind and (there.url or there.title) == (new.url or new.title)
