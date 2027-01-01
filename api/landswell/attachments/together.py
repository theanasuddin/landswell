"""Whether a letter and the CV that goes with it tell of the same things."""

import re
from collections.abc import Iterable, Iterator, Sequence

from landswell.attachments.kinds import joined
from landswell.cv.document import Cv
from landswell.cv.skills import best_of
from landswell.db.models import ProfileItem
from landswell.letters.text import as_people_say
from landswell.reading.skills import find_skills, slugify

# What these are known by is where they were. The rest have a title that says what they are.
_BY_PLACE = ("experience", "education", "volunteering")
# "Go" or "IT" as the name of a project can stand in a sentence for something else.
_SHORTEST = 4
_MOST = 3


def left_off(
    letter: str, cv: Cv, items: Iterable[ProfileItem], most_skills: int | None
) -> list[str]:
    """A note when a letter names something from the profile that isn't on the CV beside it.
    Whoever reads both would look for it there."""
    if not letter:
        return []
    there = _on_it(cv, best_of(cv, most_skills))
    names = [name for name in _names(items) if _in(name, letter) and not _in(name, there)]
    printed = {found.skill.slug for found in find_skills(there)}
    listed = {slugify(skill): skill for skill in cv.skills if not _in(skill, there)}
    named = (found.skill.slug for found in find_skills(letter, about=frozenset(listed)))
    names += [listed[slug] for slug in named if slug in listed and slug not in printed]
    names = list(dict.fromkeys(names))[:_MOST]
    if not names:
        return []
    it = "it" if len(names) == 1 else "them"
    return [f"Your letter names {joined(names)}, and this CV leaves {it} out."]


def _names(items: Iterable[ProfileItem]) -> Iterator[str]:
    for item in items:
        name = item.organization if item.kind in _BY_PLACE else item.title
        if name and len(said := as_people_say(name)) >= _SHORTEST:
            yield said


def _on_it(cv: Cv, skills: Sequence[str]) -> str:
    """Everything that stands on the CV and could name something."""
    said = [cv.headline.text, cv.summary.text, ", ".join(skills)]
    for section in cv.sections:
        for entry in section.entries:
            said += [entry.title, entry.organization, *(line.text for line in entry.lines)]
    return "\n".join(said)


def _in(name: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.I) is not None
