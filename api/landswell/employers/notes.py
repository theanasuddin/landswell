"""Notes about an employer: one fact each, with the words it rests on.

A model writes them from pages that anyone could have made, so each one has to bring a quote that
stands on its page, letter by letter. Its numbers have to be in the quote and its names on the
page. Whatever praises them, names a person or has an address in it stays out.
"""

import re
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from typing import Literal, get_args

from landswell.documents.redact import redact
from landswell.letters.style import worn_out
from landswell.llm.grounding import Line, all_skills, stems_of, unknown_names
from landswell.llm.plain import has_link, tidy_sentence
from landswell.reading.numbers import digits_of, numbers_in, written_in_digits
from landswell.reading.skills import find_skills
from landswell.sources.text import fold, guess_language

Topic = Literal["does", "customers", "team", "tech", "ways", "news", "numbers", "other"]
# In the order that people read them in.
TOPICS: tuple[Topic, ...] = get_args(Topic)
SHORTEST, LONGEST = 20, 240
# A quote of fewer words could be from anywhere.
FEWEST_WORDS, MOST_QUOTED = 3, 320
# So much in common, and it's the same note.
THE_SAME = 0.7

_A_PERSON = re.compile(
    r"\b(?:CEO|CTO|COO|CFO|CPO|founders?|co-?founders?|chair(?:man|woman|person)?|president|"
    r"director|head of \w+|professor|manager|rector|minister)\b[^.]{0,30}?\b"
    r"[A-ZÄÖÅ][a-zäöåé-]+ [A-ZÄÖÅ][a-zäöåé-]+|"
    r"[A-ZÄÖÅ][a-zäöåé-]+ [A-ZÄÖÅ][a-zäöåé-]+(?:,| is| was|\s\() ?(?:the |its |their )?"
    r"(?:CEO|CTO|COO|CFO|CPO|founder|co-?founder|chair|president|professor|director)\b"
)
# "The best employer in the world", and not "Named the best employer of 2026".
_PRAISE = re.compile(
    r"\b(?:the|world's|\w+land's|a) (?:very )?(?:best|greatest|finest|coolest|nicest|number one) "
    r"(?:[\w-]+ )?(?:compan\w+|employers?|places?|teams?|workplaces?|people|colleagues|jobs?)\b",
    re.IGNORECASE,
)
_BY_OTHERS = re.compile(r"\b(?:award\w*|named|ranked|rated|voted|chosen|prize|survey|list)\b", re.I)


@dataclass(frozen=True)
class Note:
    about: Topic
    # "They run card payments for banks in 16 countries."
    says: str
    quote: str | None = None


@dataclass(frozen=True)
class Shown:
    """A page the way a model got it."""

    title: str
    text: str


def held(about: Topic, says: str, quote: str, page: Shown, name: str) -> Note | None:
    """The note, if its page backs it."""
    says = tidy_sentence(says)
    there = _on_the_page(" ".join(quote.split()).strip(" \"'\u201c\u201d"), page.text)
    if there is None or not SHORTEST <= len(says) <= LONGEST:
        return None
    if redact([says]) != [says] or has_link(says) or _A_PERSON.search(says) or worn_out(says):
        return None
    if _PRAISE.search(says) and not _BY_OTHERS.search(says):
        return None
    if not _numbers_hold(says, there):
        return None
    whole = [Line(page.title), Line(page.text)]
    # A name can look different in a Finnish sentence: "Tampereella".
    in_english = guess_language(page.text) in (None, "en")
    if _tools_missing(says, whole, in_english) or (in_english and unknown_names(says, whole, name)):
        return None
    return Note(about, says, there)


def _tools_missing(says: str, page: Collection[Line], in_english: bool) -> bool:
    """Whether a note names a skill that the page doesn't. "Machine learning" has another name in
    Finnish, and Kubernetes hasn't."""
    there = all_skills(page)
    words = f" {fold(' '.join(map(str, page)))} "
    return any(
        found.skill.slug not in there
        and f" {fold(said := says[found.start : found.end])} " not in words
        and (in_english or said != said.lower())
        for found in find_skills(says, about=there)
    )


def _on_the_page(quote: str, text: str) -> str | None:
    """Models leave something out with three dots now and then. Then the longest part counts."""
    there = f" {fold(text)} "
    parts = sorted(re.split(r"\s*(?:\u2026|\.\.\.|\[[^\]]*\])\s*", quote), key=len, reverse=True)
    for part in parts:
        if len(part.split()) >= FEWEST_WORDS and f" {fold(part)} " in there:
            return part[:MOST_QUOTED].rsplit(" ", 1)[0] if len(part) > MOST_QUOTED else part
    return None


# "Million" in the languages of the north, and how it's shortened.
_SCALES = {
    "thousand": r"tuhat\w*|tuhansi\w*|tusen|tausend",
    "million": r"miljoon\w*|milj|miljon(?:er)?|mn|mio|mill|millionen|meur",
    "billion": r"miljard\w*|mrd|md|milliard\w*",
}


def _numbers_hold(says: str, quote: str) -> bool:
    there = numbers_in(quote) | numbers_in(_with_english_numbers(quote))
    return all(digits_of(number) in there for number in written_in_digits(says))


def _with_english_numbers(text: str) -> str:
    """ "2.5 million" for "2,5 miljoonaa", and "1,400" for "1.400"."""
    for english, others in _SCALES.items():
        text = re.sub(rf"(?<=\d)([ \u00a0]?)(?:{others})\b\.?", rf"\1{english}", text, flags=re.I)
    return re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", ",", text)


def is_the_same(one: str, other: str) -> bool:
    mine, theirs = stems_of(one).keys(), stems_of(other).keys()
    fewest = min(len(mine), len(theirs))
    return fewest > 0 and len(mine & theirs) >= THE_SAME * fewest


def without_doubles(notes: Iterable[Note], known: Sequence[str] = ()) -> list[Note]:
    kept: list[Note] = []
    for note in notes:
        if not any(is_the_same(note.says, each) for each in [*known, *(one.says for one in kept)]):
            kept.append(note)
    return kept


def mark_of(says: str, quote: str | None) -> str:
    """What stays the same about a note when its page is read again and it's worded anew."""
    return fold(quote or says)[:400]
