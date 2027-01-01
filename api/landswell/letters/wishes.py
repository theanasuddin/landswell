"""What an ad wants to read in an application: "a motivation letter describing your research".

Most ads only ask for a letter. Those that say what it's for, such as universities and teams that
read every letter, mean it, and a letter about something else doesn't get far.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache

from landswell.attachments.asked import asked_in
from landswell.letters.plan import Length
from landswell.reading.applying import LETTER, Said, sentences_in
from landswell.reading.one_language import one_version

MOST_WISHES = 5
# A question of so many words has several parts.
MANY_WORDS = 30
_LONGEST = 420

_IN_IT = re.compile(
    rf"\b(?:{LETTER}|(?:in|with|as part of) (?:your|the) (?:job )?application|"
    rf"hakemuks(?:essa|essasi|eesi|essanne)|ansökan|ansökningsbrev|bewerbung)\b",
    re.I,
)
# What a letter does: it describes, explains or tells.
_TELLS = (
    r"(?:describ(?:e|es|ing)|explain(?:s|ing)?|outlin(?:e|es|ing)|detail(?:s|ing)|"
    r"highlight(?:s|ing)?|summari[sz](?:e|es|ing)|tell(?:s|ing)? us|let us know|telling|"
    r"describe|mention(?:s|ing)?|address(?:es|ing)|"
    r"(?:stat|shar|includ|writ)(?:e|ing)(?: a few (?:words|lines))?(?: about| on)?|"
    r"(?<=letter )about|"
    r"kerro\w*|kertoi\w*|kuvaa\w*|kuvaile\w*|kuvail\w+|perustele\w*|esittele\w*|mainitse\w*|"
    r"berätta\w*|beskriv\w*|motivera\w*|förklara\w*|"
    r"beschreib\w*|erzähl\w*|erklär\w*|begründ\w*|schildere?\w*)"
)
# What it's about: "why you", "your experience with", "a system you've built".
_ABOUT = (
    r"(?:why|what|how|which|when|where|who|your?|an?|one|examples?|the|any|"
    r"miksi|mitä|miten|mikä|millai\w+|mistä|\w+(?:si|sesi|stasi|taidoistasi)|"
    r"varför|vad|hur|vilk\w+|din|ditt|dina|"
    r"warum|was|wie|welche\w*|dein\w*|ihre?\w*|sie)"
)
# "Write your cover letter by hand", "including your CV" and "describe your attachments" are about
# the papers themselves.
_A_PAPER = (
    r"(?:your?|an?|the|din|ditt|dein\w*) (?:\w+ )?(?:cv|resum\w+|cover|letter|application|"
    r"attachments?|lebenslauf|anschreiben|brev|ansökan)"
)
_SAYS = re.compile(rf"\b{_TELLS}\b[\s,:]+(?:\w+[\s,]+){{0,4}}?(?={_ABOUT}\b)(?!{_A_PAPER}\b)", re.I)
_ASKS_MORE = re.compile(
    rf"^\W*(?:please |kindly |also |and |in addition,? |we'd (?:also )?like you to |"
    rf"we would (?:also )?like you to ){{0,4}}{_TELLS}\b",
    re.I,
)
_PAY = re.compile(
    r"\b(?:(?:salary|pay|compensation|wage|remuneration)[\s-]+(?:\w+ )?"
    r"(?:expectations?|requests?|requirements?|wish(?:es)?|proposal)|desired salary|"
    r"palkkatoi\w+|palkkapyyn\w+|palkkaodotu\w+|löneanspråk|löneönskemål|lönekrav|"
    r"gehalts(?:vorstellung|wunsch|erwartung)\w*)\b",
    re.I,
)
_START = re.compile(
    r"\b(?:start(?:ing)?[\s-]+(?:date|time)(?! (?:is|was|will|on)\b| ?:)|"
    r"when you (?:could|can|would be able to|are able to|are available to) (?:start|begin|join)|"
    r"(?:your )?availability|notice period|"
    r"aloitu(?:s|ksen )(?:ajankoh\w+|päiv\w+|aik\w+)|(?:milloin|koska) (?:voit|voisit) aloittaa|"
    r"tillträd\w+|när du kan börja|(?:start|eintritts)(?:termin|datum)\w*|kündigungsfrist)\b",
    re.I,
)
# "If your wish is higher, give a reason" isn't a question for everyone, and help that someone
# needs for an interview is between them and the employer.
_NOT_FOR_ALL = re.compile(
    r"\b(?:if you (?:need|require|want|would like|have)|should you|mikäli|jos|"
    r"om du (?:har|behöver)|falls|wenn du|accommodat\w+|adjustments?|disabilit\w+|erityi\w+ tu\w+|"
    r"(?:how|where) (?:did )?you (?:heard?|found?) (?:about|of|us))\b",
    re.I,
)
_AND = re.compile(r"(?=,|\s(?:and|sekä|ja|och|samt|und|sowie)\s)")
_MACHINE = (
    r"(?:(?:generative |gen)?AI|A\.I\.|ChatGPT|LLMs?|AI[\s-]generated|AI[\s-]written|"
    r"language models?|tekoäly\w*|KI(?:-\w+)?|AI-genererad\w*)"
)
_WRITTEN = (
    r"(?:writ(?:e|es|ing|ten)|letters?|applications?|answers?|responses?|words|text|apply|applying|"
    r"hakemu\w+|kirjoit\w+|vastau\w+|ansök\w*|skriv\w*|svar\w*|bewerb\w*|schreib\w*|antwort\w*)"
)
_BY_HAND = re.compile(
    rf"\b(?:without|don['\u2019]t use|do not use|not (?:use|using|by|from|with)|no|avoid|"
    rf"rather than|instead of|prefer\w*\b[^.;]{{0,40}}\bover|"
    rf"ilman|älä käytä|utan|ohne|nicht)\b[^.;]{{0,30}}\b{_MACHINE}\b|"
    rf"\b(?:don['\u2019]t|do not|won['\u2019]t|never|emme) (?:read|accept|consider|lue)\b"
    rf"[^.;]{{0,60}}\b{_MACHINE}\b|"
    rf"\b{_MACHINE}\b[^.;]{{0,40}}\b(?:not (?:accepted|allowed|welcome)|won['\u2019]t be (?:read|"
    rf"considered)|(?:will be )?(?:rejected|disqualified))|\bby hand\b|\bkäsin\b|\bför hand\b",
    re.I,
)
# What forms have people agree to: "I use only my own words", "the use of AI will disqualify you".
_OWN_WORDS = re.compile(
    rf"\bonly (?:use )?(?:my|your) own words\b|\bin (?:my|your) own words,? (?:and )?without\b|"
    rf"\buse of (?:\w+ ){{0,3}}?{_MACHINE}\b[^.;]{{0,160}}\b(?:disqualif\w+|not (?:allowed|"
    rf"permitted|accepted|tolerated)|prohibited|forbidden|reject\w*)|"
    rf"\bplagiari\w+\b[^.;]{{0,80}}\b{_MACHINE}\b",
    re.I,
)
# What the employer does with such tools says nothing about the person's text.
_THEIR_TOOLS = re.compile(
    r"\b(?:we (?:may |might |can |sometimes )?use|our (?:recruit|hiring|team|process)\w*|"
    r"(?:hiring|final) decisions?|screening|look\w* like|support(?:s|ed)? (?:our|the|parts)|"
    r"build\w*|product)\b",
    re.I,
)


def wants_own_words(said: str) -> bool:
    """Whether a line in a form says that it wants no text from a machine."""
    if _THEIR_TOOLS.search(said) and not _OWN_WORDS.search(said):
        return False
    return bool(
        _OWN_WORDS.search(said)
        or (_BY_HAND.search(said) and re.search(rf"\b{_WRITTEN}\b", said, re.I))
    )


@dataclass(frozen=True)
class Wishes:
    """In the ad's own sentences."""

    say: tuple[str, ...] = ()
    # What only the person can answer, and no model ever hears
    pay: str | None = None
    start: str | None = None
    # It wants no text from a machine
    by_hand: str | None = None
    most_pages: int | None = None

    @property
    def length(self) -> Length:
        """How long a letter goes with that. Four paragraphs have no room for four answers."""
        words = sum(len(sentence.split()) for sentence in self.say)
        many = words >= MANY_WORDS or (bool(self.say) and (self.most_pages or 0) > 1)
        return "page" if many else "usual"

    def __bool__(self) -> bool:
        return bool(self.say or self.pay or self.start or self.by_hand or self.most_pages)


@lru_cache(maxsize=512)
def wishes_in(html: str) -> Wishes:
    pay: str | None = None
    start: str | None = None
    by_hand: str | None = None
    about = False
    for said in (all_said := list(sentences_in(one_version(html).blocks))):
        sentence = said.text
        # "Send us your letter (yes, we read them!) and the day when you could start."
        about = said.about_applying or (about and said.goes_on)
        if (
            by_hand is None
            and _BY_HAND.search(sentence)
            and (re.search(rf"\b{_WRITTEN}\b", sentence, re.I) or about)
            and not _THEIR_TOOLS.search(sentence)
        ):
            by_hand = _short(sentence)
        if not about or _NOT_FOR_ALL.search(sentence):
            continue
        if pay is None and _PAY.search(sentence):
            pay = _short(sentence)
        if start is None and _START.search(sentence):
            start = _short(sentence)
    letter = asked_in(html).ask_for("letter")
    return Wishes(
        say=tuple(dict.fromkeys(map(_short, _to_say(all_said))))[:MOST_WISHES],
        pay=pay,
        start=start,
        by_hand=by_hand,
        most_pages=letter.most_pages if letter else None,
    )


# What a letter has in it when it answers these.
_SAYS_PAY = re.compile(r"\u20ac|\b(?:euros?|eur|salary|palkk\w+|lön\w*|gehalt\w*)\b", re.I)
_SAYS_START = re.compile(
    r"\b(?:(?:can|able to|free to|happy to) (?:\w+ )?(?:start|begin|join)|notice period|"
    r"available (?:from|to start)|start(?:ing)? (?:date|in|on)|aloit\w+|börja|tillträda|"
    r"anfangen)\b",
    re.I,
)


def left_to_say(wishes: Wishes, letter: str) -> list[str]:
    """What the ad asks that no model answers, and the letter doesn't say yet."""
    left = [
        said
        for asked, there, said in (
            (wishes.pay, _SAYS_PAY, "what you'd like to earn"),
            (wishes.start, _SAYS_START, "when you could start"),
        )
        if asked and not there.search(letter)
    ]
    if not left:
        return []
    return [f"The ad asks {' and '.join(left)}. Say it in the letter or in the form."]


def _to_say(all_said: list[Said]) -> Iterator[str]:
    """The sentences that say what the letter should be about."""
    wished = False
    for said in all_said:
        sentence = said.text
        if not said.goes_on:
            wished = False
        if _NOT_FOR_ALL.search(sentence):
            wished = False
            continue
        listed = said.under is not None and bool(_IN_IT.search(said.under) and _tells(said.under))
        wished = (
            listed
            or (_IN_IT.search(sentence) is not None and _says(sentence))
            or (wished and _ASKS_MORE.match(sentence) is not None)
        )
        if wished and (rest := _for_the_letter(sentence)):
            yield rest


def _for_the_letter(sentence: str) -> str | None:
    """Without "and tell us your salary request", which is for the person to answer."""
    rest = sentence
    for practical in (_PAY, _START):
        if match := practical.search(rest):
            before = _AND.split(rest[: match.start()])[:-1]
            rest = f"{rest[: match.start()][: sum(map(len, before))].rstrip(' ,')} …"
    return rest if rest == sentence or _says(rest) else None


def _tells(line: str) -> bool:
    return re.search(rf"\b{_TELLS}\b", line, re.I) is not None


def _says(sentence: str) -> bool:
    """Whether it says what to write, and not only "tell us about yourself"."""
    return any(len(sentence[match.end() :].split()) >= 3 for match in _SAYS.finditer(sentence))


def _short(sentence: str) -> str:
    sentence = sentence.strip(" -\u2022*\u00b7\t")
    if len(sentence) <= _LONGEST:
        return sentence
    return f"{sentence[:_LONGEST].rsplit(' ', 1)[0]} …"
