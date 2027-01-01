"""Which notes about an employer a model gets to write from: a few that say something new and have
to do with the job."""

from collections.abc import Collection, Mapping, Sequence

from landswell.employers.notes import Topic, is_the_same
from landswell.employers.store import Known
from landswell.llm.grounding import PLAIN, Line, stems_of

MOST_OWN, MOST_NOTES, MOST_ABOUT_ONE = 4, 4, 2
# What an employer does for whom says most in a letter. Nobody wants to read their own turnover.
_WORTH: Mapping[Topic, float] = {
    "does": 3.0, "customers": 3.0, "ways": 2.5, "news": 2.0, "tech": 2.0, "team": 1.0,
    "other": 0.5, "numbers": 0.0,
}  # fmt: skip
# Words that a note shares with the ad count up to so many.
_MOST_SHARED = 4


def chosen(known: Known, ad: Sequence[Line]) -> tuple[Line, ...]:
    """What the person knows themselves comes first."""
    words = {stem for line in ad for stem in stems_of(line.text) if stem not in PLAIN}
    new = [line for line in known.own_lines if not _is_in(line, ad)]
    closest = sorted(new, key=lambda line: -_shared(line, words))[:MOST_OWN]
    picked = [line for line in new if line in closest]
    notes = [
        (line, each.note.about)
        for line, each in known.from_notes
        if not _is_in(line, [*ad, *picked])
    ]
    notes.sort(key=lambda each: -(_WORTH[each[1]] + _shared(each[0], words)))  # type: ignore[index]
    about: list[str] = []
    for line, topic in notes:
        if _WORTH[topic] and about.count(topic) < MOST_ABOUT_ONE and len(about) < MOST_NOTES:  # type: ignore[index]
            about.append(topic)
            picked.append(line)
    return tuple(picked)


def _shared(line: Line, words: Collection[str]) -> int:
    return min(len(stems_of(line.text).keys() & words), _MOST_SHARED)


def _is_in(line: Line, others: Collection[Line]) -> bool:
    return any(is_the_same(line.text, other.text) for other in others)
