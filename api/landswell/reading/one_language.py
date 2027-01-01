"""Ads that say everything twice, as those of Finnish universities and cities often do: first in
Finnish, then in English.

Read as one text, such an ad is in Finnish, asks for each thing twice and sounds as if nobody could
do without the language. So only one of its versions counts: the English one where there is one, and
otherwise the one that comes first.
"""

import re
from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import groupby

from landswell.reading.blocks import Block, Section, parse_blocks, split_sections
from landswell.sources.text import fold, guess_language


def _words(listed: str) -> frozenset[str]:
    return frozenset(listed.split())


# Small words that tell a language from its neighbours, folded: "että" is "etta" here.
_SMALL_WORDS: Mapping[str, frozenset[str]] = {
    "en": _words(
        "a an and are as at be by can for from has have if in into is it of on or our that "
        "the their them they this to we well who will with work you your"
    ),
    "fi": _words(
        "ei eli etta ettei hae haku hakuaika ja joiden joissa joka jonka jos jossa jotka kaikki "
        "kanssa klo kuin kun lisaksi me meidan meilla meille mukaan mutta muun myos noin olemme "
        "olet oma omaa on ovat paattyy se seka sen sina sinua sinulla sinulle sinun sita tai tama "
        "taman tassa tyo tyon tyossa uusi vai voi voit yhdessa"
    ),
    "sv": _words(
        "att av dig din ditt dina den det du eller en ett for fran har hos i inom inte kan med "
        "och ocksa oss pa samt som till tillsammans var vi vill ar"
    ),
    "da": _words(
        "af at de den det dig din dine dit du eller en er et for fra har hos i ikke inden kan "
        "med og ogsa os pa sammen samt som til vi vil vores"
    ),
    "no": _words(
        "a av de den det deg din ditt dine du eller en er et for fra har hos i ikke innen kan "
        "med og ogsa oss pa sammen samt som til var vare vi vil"
    ),
    "de": _words(
        "als am an auch auf aus bei bist das dein deine dem den der dich die dir du ein eine "
        "einem einen einer es fur hast ihre im in ist mit oder sich sie sind sowie uber und "
        "uns unser unsere von was wir zu zum zur"
    ),
    "nl": _words(
        "aan als bij dat de die een en het hun ik in is je jij jouw met naar niet of om onze "
        "ook op te tot van voor waar wat we werk wij wordt zijn"
    ),
    "fr": _words(
        "au aux avec ce ces dans de des du en est et la le les nos notre nous ou par plus "
        "pour que qui sont sur tu un une vos votre vous"
    ),
    "es": _words(
        "al como con de del el en es esta la las los mas nuestra nuestro o para por que se "
        "sus tu tus un una y"
    ),
    "it": _words(
        "ai al che come con da dei del della di e gli i il in la le nel nostra nostro o per "
        "piu sono su tua tuo un una"
    ),
}
# Finnish says with endings what others say with small words: "kokemusta Pythonista".
_FINNISH_ENDING = re.compile(
    r"\w{3,}(?:ssa|sta|lla|lta|lle|ksi|iin|aan|een|mme|nen|sesi|tta|taa|ina|jen|vat|misen|uus|"
    r"uuden|oita|eita)"
)
# What a line has to have of them, as a part of its words. English has the most by far.
_ENOUGH = 0.15

# A heading or a short item says too little by itself, so each change of language costs as much as
# this many letters that would be in the wrong one.
_CHANGE, _MOST_FOR_A_LINE = 300, 240

# Two versions of an ad are about as long as each other, and have as many points in their lists.
# An introduction to the company in English isn't one.
_SHORTEST, _AS_LONG, _AS_MANY = 500, 0.55, 0.6
_A_LIST = 4


# "(2-4 positions)", ", 2 tehtävää", and the "-position" that some put behind a name in brackets.
_HOW_MANY = re.compile(
    r"(?<![\s,(])[\s,(]*+\d{1,2}(?:\s?[-\u2013]\s?\d{1,2})? "
    r"(?:open )?(?:positions?|posts|vacancies|tehtävää|paikkaa|tjänster|befattningar|stellen)"
    r"\)?\s*+$",
    re.I,
)
_A_POST = re.compile(r"(?<=\)) ?-(?:position|post|tehtävä|tjänst)$", re.I)


@dataclass(frozen=True)
class OneLanguage:
    """What counts of an ad."""

    blocks: list[Block]
    # None when nobody can tell
    language: str | None
    # The languages of the versions that don't count
    also_in: tuple[str, ...] = ()

    @property
    def text(self) -> str:
        return "\n".join(block.text for block in self.blocks)


@dataclass(frozen=True)
class _Stretch:
    language: str
    start: int
    blocks: Sequence[Block]

    @property
    def length(self) -> int:
        return sum(len(block.text) for block in self.blocks)

    @property
    def points(self) -> int:
        return sum(block.kind == "item" for block in self.blocks)


def in_one_language(blocks: list[Block]) -> OneLanguage:
    stretches = list(_stretches(blocks))
    longest: dict[str, _Stretch] = {}
    for each in stretches:
        if each.language not in longest or each.length > longest[each.language].length:
            longest[each.language] = each
    first = min(longest.values(), key=lambda each: each.start, default=None)
    kept = longest.get("en", first)
    others = [each for each in longest.values() if kept and each is not kept and _same(kept, each)]
    if not kept or not others:
        # "About us" in English around an ad in German doesn't make it an English one.
        main = max(longest.values(), key=lambda each: each.length, default=None)
        ad = OneLanguage(blocks, main.language if main else None)
        return ad if main else replace(ad, language=guess_language(ad.text))
    out = {at for each in others for at in range(each.start, each.start + len(each.blocks))}
    return OneLanguage(
        [block for at, block in enumerate(blocks) if at not in out],
        kept.language,
        tuple(each.language for each in sorted(others, key=lambda each: each.start)),
    )


def one_version(html: str) -> OneLanguage:
    return in_one_language(parse_blocks(html))


def title_of(title: str, ad: OneLanguage) -> str:
    """ "Tutkija / Researcher" is one job. "Data engineer / Data scientist" may be two."""
    halves = [without_number(half) for half in re.split(r"\s+[/|]\s+", title)]
    if not ad.also_in or len(halves) != 2:
        return title
    if fold(halves[0]) == fold(halves[1]):
        return halves[0]
    said = f" {fold(ad.text)}"
    known = [
        half
        for half in halves
        if all(f" {word}" in said for word in fold(half).split() if len(word) > 3)
    ]
    return known[0] if len(known) == 1 else title


def without_number(title: str) -> str:
    """ "Researcher (2-4 positions)" without how many of them they look for."""
    return _A_POST.sub("", _HOW_MANY.sub("", title)) or title


def sections_of(html: str) -> list[Section]:
    return split_sections(one_version(html).blocks)


def _same(one: _Stretch, other: _Stretch) -> bool:
    short, long = sorted((one.length, other.length))
    few, many = sorted((one.points, other.points))
    return (
        short >= _SHORTEST
        and short >= _AS_LONG * long
        and (many < _A_LIST or few >= _AS_MANY * many)
    )


def _stretches(blocks: Sequence[Block]) -> Iterator[_Stretch]:
    """Runs of lines in one language. Single lines in another one don't break them."""
    spoken = [language_of(block.text) for block in blocks]
    there = [language for language, _ in Counter(filter(None, spoken)).most_common()]
    if not there:
        return
    path = _smoothest(blocks, spoken, there)
    at = 0
    for language, run in groupby(path):
        size = len(list(run))
        yield _Stretch(language, at, blocks[at : at + size])
        at += size


def _smoothest(
    blocks: Sequence[Block], spoken: Sequence[str | None], there: Sequence[str]
) -> list[str]:
    """A language for every line, with as few changes as their words allow."""
    costs = dict.fromkeys(there, 0)
    steps: list[dict[str, str]] = []
    for block, language in zip(blocks, spoken, strict=True):
        cheapest = min(there, key=lambda each: costs[each])
        before = {
            each: each if costs[each] <= costs[cheapest] + _CHANGE else cheapest for each in there
        }
        wrong = min(len(block.text), _MOST_FOR_A_LINE) if language else 0
        costs = {
            each: costs[before[each]]
            + _CHANGE * (before[each] != each)
            + wrong * (language is not None and language != each)
            for each in there
        }
        steps.append(before)
    last = min(there, key=lambda each: costs[each])
    path = [last]
    for before in reversed(steps[1:]):
        path.append(before[path[-1]])
    return path[::-1]


def language_of(line: str) -> str | None:
    """What a single line is written in, when its words tell."""
    words = fold(line).split()
    if len(words) < 3:
        return None
    found = {language: _count(words, small) for language, small in _SMALL_WORDS.items()}
    found["fi"] += sum(
        word not in _SMALL_WORDS["fi"] and bool(_FINNISH_ENDING.fullmatch(word)) for word in words
    )
    (best, most), (_, second) = Counter(found).most_common(2)
    return best if most >= max(2, _ENOUGH * len(words)) and most > second else None


def _count(words: Collection[str], small: Collection[str]) -> int:
    return sum(word in small for word in words)
