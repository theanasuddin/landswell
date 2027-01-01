"""Which documents an ad asks for, in its own words.

Of 1,403 ads that we looked at, nearly all want a CV and nothing else by name. The words for the
rest have other meanings there: a product portfolio, clear recommendations, a certification that
comes with the job. So a word only counts where the sentence is about applying, or stands in a list
of what to attach.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal, get_args

from landswell.cv.wording import PaperLanguage
from landswell.reading.applying import LETTER, sentences_in
from landswell.reading.one_language import one_version

Wanted = Literal[
    "cv", "letter", "work_sample", "transcript", "diploma", "work_certificate", "certificate",
    "reference", "statement",
]  # fmt: skip

_WORDS: dict[Wanted, str] = {
    "cv": r"cv(?:[:\u2019']?(?:s[ie]|n|t|si))?|r[eé]sum[eé]|curriculum vitae|ansioluettelo\w*|"
    r"meritförteckning|lebenslauf\w*",
    "letter": LETTER,
    "work_sample": r"(?<!teaching )portfolios?|portfoliota?si|portfolion|"
    r"(?:work|writing|code|design) samples?|"
    r"(?:samples?|examples?) of (?:your |previous |past |earlier )*(?:work|code|writing|projects)|"
    r"työnäyt\w+|arbetsprov\w*|arbeitsprobe\w*",
    "transcript": r"(?:academic |study |grade )?transcripts?(?: of (?:academic )?(?:records?|"
    r"studies|grades))?|study records?|opintosuoritusot\w+|suoritusotte\w+|opintorekisteriot\w+|"
    r"(?:studie|betygs|registerut|resultat)utdrag\w*|noten(?:übersicht|spiegel|auszug)|"
    r"leistungsnachweise?",
    "diploma": r"(?:degree|graduation) certificates?|diplomas?|copies of (?:your )?degrees?|"
    r"tutkintotodistu\w+|examens(?:bevis|betyg)|(?:abschluss|hochschul|bachelor|master)zeugnis\w*",
    "work_certificate": r"(?:work|employment|employer) certificates?|certificates? of employment|"
    r"työtodistu\w+|arbetsintyg|tjänstgöringsintyg|arbeitszeugnis\w*",
    "certificate": r"certificates|todistu(?:kset|ksesi|ksia|själjennö\w+)|"
    r"kopior av (?:betyg|intyg)|betyg och intyg|zeugnisse[ns]?|zertifikaten?|nachweisen?",
    "reference": r"references|referees|(?:reference|recommendation) letters?|"
    r"letters? of (?:recommendation|reference)|suosittelij\w+|suosituskirj\w+|referenser|"
    r"referenzen|referenzschreiben",
    # What universities want, and now and then others
    "statement": r"research (?:plans?|proposals?|statements?|interests statement)|"
    r"(?:personal|teaching|diversity) statements?|"
    r"statements? of (?:purpose|research(?: interests)?|teaching(?: philosophy)?)|"
    r"teaching (?:portfolio|philosophy)|(?:list of|selected) publications|publications? lists?|"
    r"tutkimussuunnitelm\w+|julkaisuluettelo\w*|(?:opetus|pedagogi\w+ )portfolio\w*|"
    r"opetusansio\w+|forskningsplan\w*|publikationslista\w*|pedagogisk (?:meritp|p)ortfölj|"
    r"forschungs(?:plan|konzept|vorhaben)\w*|publikationsliste|lehrkonzept\w*",
}
_NOUNS = {
    what: re.compile(rf"(?<![\w-])(?:{words})(?![\w-])", re.I) for what, words in _WORDS.items()
}
# The same words in another sense, for all that they stand in such a sentence.
_ANOTHER_SENSE = re.compile(
    r"\b(?:product|project|patent|ip|customer|client|application|service|property|brand|"
    r"investment|technology|solution|our|their|its|the|company['\u2019]s) portfolios?\b|"
    r"\bportfolios? (?:of|manage\w+|review\w*|compan\w+|strateg\w+|planning|governance)\b|"
    r"\b(?:security|ssl|tls|digital|root|client|x\.?509) certificates\b|"
    r"\b(?:manage|issue|renew|rotate)\w* certificates\b|"
    r"\b(?:background|reference) checks?\b|\bcheck(?:ing)? references\b",
    re.I,
)
# "A portfolio that shows how you work" is asked for wherever it stands.
_PORTFOLIO_THAT = re.compile(
    r"^\W*(?:an? |your |(?:a )?strong |link to (?:an? |your ))*(?:online )?portfolio\b"
    r"(?=.{0,40}\b(?:demonstrat|show|with (?:examples|work)|that|of (?:work|your|shipped)|"
    r"or (?:github|examples|work)))",
    re.I,
)
_OPTIONAL = re.compile(
    r"\b(?:optional(?:ly)?|if (?:you have|you like|available|applicable|any|relevant)|bonus|"
    r"(?:is|as) a plus|feel free|voluntary|nice to have|"
    r"you (?:can|may|could) (?:also|add|attach|include)|"
    r"and/or|ja/tai|mahdollinen|mahdollise\w*|halutessasi|mielellään|"
    r"voit (?:myös|halutessasi)|valinnai\w+|gärna|om du (?:har|vill)|"
    r"valfri\w*|gerne|optional|falls vorhanden|wenn du (?:magst|möchtest|hast))\b",
    re.I,
)
_NO_LETTER = re.compile(
    rf"\b(?:no|without an?|instead of an?|skip the|forget the|don['\u2019]t need an?|"
    rf"do not need an?|(?:not|don['\u2019]t) (?:require|ask for|want|read) (?:an? )?|"
    rf"no need (?:for|to (?:write|send|attach)) an?|ei (?:tarvita|vaadita)|"
    rf"emme (?:tarvitse|kaipaa)|ilman|inget|ingen|utan|kein|ohne)\s"
    rf"(?:formal |separate |erillis\w+ )?(?:{LETTER})|"
    rf"(?:{LETTER})\s(?:is |are |ist |är )?(?:not (?:required|needed|necessary|mandatory)|"
    r"unnecessary|optional|ei (?:tarvita|ole)|behövs inte|nicht (?:nötig|erforderlich|notwendig))",
    re.I,
)
_ONE_FILE = re.compile(
    r"\b(?:(?:as|in|into) (?:a single|one)(?: combined)? (?:pdf|file|document)|"
    r"single pdf|one pdf|yhtenä (?:pdf|tiedostona)|yhdessä (?:pdf|tiedostossa)|"
    r"i en (?:pdf|fil)|als eine? (?:pdf|datei)|in einer (?:pdf|datei))",
    re.I,
)
_PAPERS = (
    r"(?:cv|r[eé]sum[eé]|cover letter|application|documents|hakemu\w+|ansökan|bewerbung\w*|"
    r"unterlagen|lebenslauf)"
)
_LANGUAGES: tuple[tuple[PaperLanguage, str], ...] = (
    ("en", r"in English|englanniksi|englanninkieli\w+|på engelska|(?:auf|in) englisch\w*"),
    ("fi", r"in Finnish|suomeksi|suomenkieli\w+|på finska|(?:auf|in) finnisch\w*"),
    ("sv", r"in Swedish|ruotsiksi|på svenska|(?:auf|in) schwedisch\w*"),
    ("de", r"in German|saksaksi|på tyska|(?:auf|in) deutsch\w*"),
)
_IN: dict[PaperLanguage, re.Pattern[str]] = {
    code: re.compile(rf"\b{_PAPERS}\b[^.!?]{{0,60}}\b(?:{words})\b", re.I)
    for code, words in _LANGUAGES
}
_NUMBERS: Mapping[str, int] = {
    "one": 1, "a": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "yhden": 1, "yksi": 1, "kahden": 2, "kaksi": 2, "kolmen": 3, "kolme": 3, "neljän": 4,
    "viiden": 5, "en": 1, "ett": 1, "två": 2, "tre": 3, "fyra": 4, "fem": 5,
    "ein": 1, "eine": 1, "einer": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5,
}  # fmt: skip
_COUNT = rf"(\d{{1,2}}|{'|'.join(_NUMBERS)})"
# "Maximum two pages", "a two-page letter", "enintään kahden sivun", "högst en sida".
_PAGES = re.compile(
    rf"\b(?:max(?:imum|\.)?(?: of| length)?|at most|up to|no (?:more|longer) than|"
    rf"not (?:more|longer|exceeding)(?: than)?|not exceed|limited to|within|"
    rf"enintään|korkeintaan|maksimissaan|maksimipituus|högst|maximalt|max|inte mer än|"
    rf"höchstens|maximal|nicht (?:mehr|länger) als)\s*:?\s*{_COUNT}[\s-]+(?:a4[\s-]+)?"
    rf"(?:pages?|sivu\w*|liuska\w*|sid(?:a|or)|seiten?)\b|"
    rf"\b{_COUNT}[\s-]+(?:a4[\s-]+)?(?:pages?|sivu\w*|sid(?:a|or)|seiten?)"
    rf"(?:\s*\(?(?:max(?:imum|\.)?|at most|tops)\b|[\s-]+(?:long |pituinen |mittainen )?"
    rf"(?:{LETTER}|cv|r[eé]sum[eé])\b)",
    re.I,
)
_LONGEST = 300
# A letter under this name should have it on its file, too.
_MOTIVATION = re.compile(
    r"motivation\w* letter|letters? of motivation|motivaatiokirj|motivations", re.I
)
_MOTIVATION_LETTER: Mapping[PaperLanguage, str] = {
    "en": "motivation letter",
    "fi": "motivaatiokirje",
    "sv": "motivationsbrev",
    "de": "Motivationsschreiben",
}


@dataclass(frozen=True)
class Ask:
    what: Wanted
    # The sentence that asks
    line: str
    optional: bool
    # How long it may be, when it says so
    most_pages: int | None = None
    # What it calls it: "Motivation letter"
    named: str = ""


@dataclass(frozen=True)
class Asked:
    documents: tuple[Ask, ...] = ()
    # The sentence that says a letter isn't needed
    no_letter: str | None = None
    # The one that wants everything in one file
    one_file: str | None = None
    # Which language they want it in, and where it says so
    written: PaperLanguage | None = None
    written_line: str | None = None

    def ask_for(self, what: Wanted) -> Ask | None:
        return next((ask for ask in self.documents if ask.what == what), None)


@lru_cache(maxsize=512)
def asked_in(html: str) -> Asked:
    """What an ad asks for. One that says everything twice asks for it once."""
    asks: dict[Wanted, Ask] = {}
    no_letter: str | None = None
    one_file: str | None = None
    written: PaperLanguage | None = None
    written_line: str | None = None
    for said in sentences_in(one_version(html).blocks):
        sentence = said.text
        if no_letter is None and _NO_LETTER.search(sentence):
            no_letter = _short(sentence)
        if not said.about_applying:
            if _PORTFOLIO_THAT.search(sentence):
                asks.setdefault("work_sample", _ask("work_sample", sentence))
            continue
        for what in get_args(Wanted):
            if what not in asks and _asks_for(what, sentence):
                asks[what] = _ask(what, sentence)
        if one_file is None and _ONE_FILE.search(sentence):
            one_file = _short(sentence)
        if written is None:
            named: list[PaperLanguage] = [
                code for code, words in _IN.items() if words.search(sentence)
            ]
            # "In Finnish or English" leaves it to them.
            if len(named) == 1:
                written = named[0]
                written_line = _short(sentence)
    if no_letter:
        asks.pop("letter", None)
    return Asked(tuple(asks.values()), no_letter, one_file, written, written_line)


def letter_called(asked: Asked, written: PaperLanguage) -> str:
    """What to call the letter, when the ad doesn't call it a cover letter."""
    ask = asked.ask_for("letter")
    return _MOTIVATION_LETTER[written] if ask and _MOTIVATION.search(ask.named) else ""


def _asks_for(what: Wanted, sentence: str) -> bool:
    plain = _ANOTHER_SENSE.sub(lambda match: "." * len(match.group()), sentence)
    return _NOUNS[what].search(plain) is not None


def _ask(what: Wanted, sentence: str) -> Ask:
    # "Send us your CV and, if you like, a few words about yourself": nobody can do without a CV.
    optional = what != "cv" and _OPTIONAL.search(sentence) is not None
    noun = _NOUNS[what].search(sentence)
    named = " ".join(noun.group().split()) if noun else ""
    return Ask(
        what, _short(sentence), optional, _pages_for(what, sentence), named[:1].upper() + named[1:]
    )


def _pages_for(what: Wanted, sentence: str) -> int | None:
    """ "A CV (at most two pages) and a cover letter of one page": each has its own."""
    limits = [
        (match.span(), _NUMBERS.get(said, 0) or int(said))
        for match in _PAGES.finditer(sentence)
        if (said := next(filter(None, match.groups())).lower()) in _NUMBERS or said.isdigit()
    ]
    nouns = {
        other: [match.span() for match in words.finditer(sentence)]
        for other, words in _NOUNS.items()
        if other in ("cv", "letter", "statement") or other == what
    }

    def apart(one: tuple[int, int], other: tuple[int, int]) -> int:
        return max(one[0] - other[1], other[0] - one[1], 0)

    for where, pages in limits:
        near = {
            other: min(apart(where, noun) for noun in spans)
            for other, spans in nouns.items()
            if spans
        }
        if near and min(near, key=lambda other: near[other]) == what:
            return pages if 0 < pages <= 10 else None
    return None


def _short(sentence: str) -> str:
    sentence = sentence.strip(" -\u2022*\u00b7\t")
    if len(sentence) <= _LONGEST:
        return sentence
    return f"{sentence[:_LONGEST].rsplit(' ', 1)[0]} …"
