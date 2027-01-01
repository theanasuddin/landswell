"""A document that someone made here, ready to be set in type."""

from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass

from landswell.attachments.kinds import WORDS
from landswell.cv.changes import key_of
from landswell.cv.document import CvEntry, CvSection, CvText
from landswell.cv.wording import WORDINGS, DateStyle, PaperLanguage
from landswell.db.models import ProfileItem
from landswell.letters.text import as_people_say
from landswell.profile.shapes import ItemKind
from landswell.reading.skills import find_skills
from landswell.sheets.shapes import (
    MOST_TOOLS,
    ChosenProject,
    Projects,
    Referee,
    References,
    Statement,
)
from landswell.sources.text import fold
from landswell.typeset.paper import Said, Sender, SheetEntry, SheetPaper, blocks_of
from landswell.typeset.points import ending_alike

# What can stand on a sheet of projects, with what's most like a project first.
KINDS: Sequence[ItemKind] = ("project", "experience", "volunteering", "publication")
_TOOLS: Mapping[PaperLanguage, str] = {
    "en": "Tools", "fi": "Työkalut", "sv": "Verktyg", "de": "Werkzeuge",
}  # fmt: skip


@dataclass(frozen=True)
class Look:
    """What a sheet takes from the design of their CV, and from who they are."""

    sender: Sender
    headline: str
    written: PaperLanguage
    dates: DateStyle | None


def paper_of(
    content: References | Projects | Statement,
    title: str | None,
    items: Collection[ProfileItem],
    look: Look,
    company: str | None = None,
) -> SheetPaper:
    if isinstance(content, References):
        entries = tuple(map(_person, content.people))
    elif isinstance(content, Projects):
        entries = tuple(_projects(content, items, look))
    else:
        # A heading waits for its text.
        entries = tuple(
            SheetEntry(part.heading or "", said=blocks_of(part.text))
            for part in content.parts
            if part.text
        )
    return SheetPaper(
        sender=look.sender,
        headline=look.headline,
        title=title or WORDS[content.kind][look.written],
        entries=entries,
        is_prose=isinstance(content, Statement),
        company=company or "",
        written=look.written,
    )


def _person(person: Referee) -> SheetEntry:
    ways = Sender("", "", person.phone or "", person.email or "", ()).ways
    return SheetEntry(
        person.name,
        place=", ".join(filter(None, [person.role, person.company])),
        said=blocks_of(person.knows),
        # An email first. Nobody likes to call someone they don't know.
        ways=tuple(reversed(ways)),
    )


def _projects(
    content: Projects, items: Collection[ProfileItem], look: Look
) -> Iterator[SheetEntry]:
    chosen = [(each, item) for each in content.chosen if (item := item_of(each, items))]
    words = WORDINGS[look.written]
    section = CvSection("project", "", tuple(_entry(item, each.left_out) for each, item in chosen))
    # The points end the way they do on the CV.
    (ended,) = ending_alike([section]) if chosen else (section,)
    for (each, item), entry in zip(chosen, ended.entries, strict=True):
        points = tuple(line.text for line in entry.lines)
        yield SheetEntry(
            item.title,
            place=entry.place,
            when=words.dates(item.start_date, item.end_date, bool(item.is_current), look.dates),
            url=item.url,
            said=(*blocks_of(each.about), *([Said(points, points=True)] if points else [])),
            names=(_TOOLS[look.written], tuple(each.tools)),
        )


def _entry(item: ProfileItem, left_out: Collection[str]) -> CvEntry:
    return CvEntry(
        key="",
        title=item.title,
        organization=item.organization or "",
        location="",
        when="",
        url=item.url,
        lines=tuple(CvText(line) for line in item.highlights if line not in left_out),
    )


def item_of(chosen: ChosenProject, items: Collection[ProfileItem]) -> ProfileItem | None:
    """What they meant, as long as it's on their profile. Another date gives it another key."""
    able = [item for item in items if item.kind in KINDS]
    by_key = next((item for item in able if key_of(item) == chosen.key), None)
    named = [item for item in able if fold(item.title) == fold(chosen.name)]
    return by_key or (named[0] if len(named) == 1 else None)


def tools_in(item: ProfileItem) -> list[str]:
    """What it was made with, as far as its own words say."""
    text = "\n".join([item.title, *item.highlights])
    names = dict.fromkeys(found.skill.name for found in find_skills(text))
    return list(names)[:MOST_TOOLS]


def says(content: References | Projects | Statement, items: Collection[ProfileItem]) -> str:
    """How much is in it: "3 people", "2 projects, 1 job" or "410 words"."""
    if isinstance(content, References):
        return _count(len(content.people), "person", "people")
    if isinstance(content, Projects):
        kinds = [item.kind for each in content.chosen if (item := item_of(each, items))]
        counts = [(kinds.count(kind), names) for kind, names in _KIND_NAMES.items()]
        found = [_count(number, *names) for number, names in counts if number]
        return ", ".join(found) or _count(0, *_KIND_NAMES["project"])
    text = " ".join(f"{part.heading or ''} {part.text}" for part in content.parts if part.text)
    return _count(len(text.split()), "word", "words")


_KIND_NAMES: Mapping[str, tuple[str, str]] = {
    "project": ("project", "projects"),
    "experience": ("job", "jobs"),
    "volunteering": ("volunteer role", "volunteer roles"),
    "publication": ("publication", "publications"),
}


def _count(number: int, one: str, more: str) -> str:
    return f"{number or 'No'} {one if number == 1 else more}"


def not_asked_yet(content: References) -> list[str]:
    """Those who haven't said yes to being on the list."""
    return [as_people_say(person.name) for person in content.people if not person.agreed]
