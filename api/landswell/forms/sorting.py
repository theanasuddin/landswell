"""Who can answer what a form asks: a model from the profile, or the person alone.

A name, a phone number or the address of a GitHub page is on the profile already, so there's
nothing to write. Neither is there where one picks from a list.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from landswell.forms.shapes import A_LINE, Field
from landswell.letters.questions import WHY_ONLY_YOU, only_they_know

Part = Literal["write", "you", "pick", "details"]


@dataclass(frozen=True)
class Mine:
    """What a form wants to know that's on a profile."""

    name: str | None = None
    email: str | None = None
    phone: str | None = None
    place: str | None = None
    links: Sequence[str] = ()
    employer: str | None = None
    role: str | None = None

    def place_for(self, asked: str) -> str | None:
        """The city, the country or both, whichever a form has room for. A profile knows no street
        and no postcode."""
        if _STREET.search(asked) or not self.place:
            return None
        city, _, country = self.place.partition(", ")
        if bool(_CITY.search(asked)) == bool(_COUNTRY.search(asked)) or not country:
            return self.place
        return city if _CITY.search(asked) else country

    def link(self, *hosts: str) -> str | None:
        return next((link for link in self.links if any(host in link for host in hosts)), None)

    @property
    def website(self) -> str | None:
        """A page of their own, or else the first that isn't LinkedIn."""
        others = [link for link in self.links if "linkedin." not in link]
        own = [link for link in others if not re.search(r"\b(?:github|gitlab)\.com", link)]
        return next(iter([*own, *others]), None)


@dataclass(frozen=True)
class Sorted:
    field: Field
    part: Part
    # Why only the person can answer
    why: str | None = None
    # What to fill in, from their profile
    yours: str | None = None

    @property
    def max_chars(self) -> int | None:
        if self.field.max_chars or self.field.kind != "line":
            return self.field.max_chars
        return A_LINE


_LINK = r"(?:profile|page|url|link|account|username|handle|address|profil\w*|osoite|linkki)"
_LEAD = (
    r"(?:please )?(?:(?:add|share|provide|enter|paste|give) )?(?:us )?(?:the |a |your |my )*"
    rf"(?:{_LINK} (?:to|of) (?:the |your |my )*)?"
)


def _only(names: str) -> re.Pattern[str]:
    """A label that says this and nothing else."""
    return re.compile(rf"{_LEAD}(?:{names})(?:\s+{_LINK})*", re.I)


_FIRST = _only(
    r"(?:(?:legal|preferred|chosen) )?(?:first|given)[ -]names?|(?:preferred|chosen|nick) ?name|"
    r"etunimi|kutsumanimi|förnamn|tilltalsnamn|vorname|rufname"
)
_LAST = _only(r"(?:legal )?(?:last|family|sur)[ -]?names?|sukunimi|efternamn|nachname|surname")
_NAME = _only(
    r"(?:(?:full|legal|whole|your) )*name|(?:koko )?nimi|(?:för- och efter)?namn|"
    r"(?:vollständiger )?name|first(?: name)? and last name|"
    r"what(?:'s| is) (?:your|the) (?:full )?name.{0,80}|"
    r".{0,20}\bname you'd (?:prefer|like)\b.{0,60}"
)
_EMAIL = _only(
    r"(?:work |personal )?e-?mail(?: ?address)?|sähköposti(?:osoite)?|e-postadress|e-post|"
    r"e-mail-adresse"
)
_PHONE = _only(
    r"(?:mobile |cell )?(?:phone|telephone|mobile|cell)(?:[ -]?number)?|puhelin(?:numero)?|"
    r"matkapuhelin(?:numero)?|telefon(?:nummer)?|mobil(?:nummer|telefon)?|handynummer"
)
_LINKEDIN = _only(
    rf"linked[ -]?in(?:[ -]{_LINK})?(?: ?(?:[/,|]|or|and) ?(?:website|portfolio|cv|github))?|"
    r"linkki linkedin-profiili\w*"
)
_GITHUB = _only(r"git ?hub(?: ?[/,|] ?(?:gitlab|website|portfolio))?|gitlab")
_WEBSITE = _only(
    r"(?:personal |own |your |other )?(?:web ?site|home ?page|web ?page|portfolio|blog)"
    r"(?: ?[/,|] ?(?:website|portfolio|blog|other))*|(?:other )?(?:links?|urls?)|"
    r"portfolio|(?:koti|verkko)sivu\w*|hemsida|webb(?:plats|sida)|webseite|linkit|länkar|"
    r"twitter(?: ?[/,|] ?x)?|stack ?overflow|dribbble|behance|kaggle|medium"
)
_PLACE = _only(
    r"(?:current |home |your )*(?:location|city|town|country|address|residence|place of residence)"
    r"(?: of residence)?(?:(?:,| and| &| ?/)? (?:city|country|state|region|province))*|"
    r"kaupunki|paikkakunta|asuinpaikka(?:kunta)?|maa|osoite|kotikunta|ort|stad|bostadsort|land|"
    r"wohnort|stadt|adresse|anschrift|zip(?: ?code)?|post(?:al)? ?code|postinumero|postnummer|plz"
)
_CITY = re.compile(
    r"\b(?:city|town|kaupun|paikkakun|kotikun|bostadsort|ort\b|stadt?\b|wohnort)", re.I
)
_COUNTRY = re.compile(r"\b(?:country|maa\b|land\b)", re.I)
_STREET = re.compile(r"\b(?:zip|postal|post ?code|postinumero|postnummer|plz|street)", re.I)
_WHERE = re.compile(
    r"(?:where|in (?:which|what) (?:city|country|town|place)|what (?:city|country)) "
    r"(?:are you|do you|is your|you are)(?: (?:currently|now|presently))? "
    r"(?:based|located|live|living|reside|residing|home)\b.{0,40}|"
    r"what is your (?:current )?(?:residence|home|location|city|country)\b.{0,40}|"
    r"wo (?:lebst|wohnst|leben|wohnen) (?:du|sie)\b.{0,20}|"
    r"(?:missä|millä paikkakunnalla) asut\b.{0,20}|var bor du\b.{0,20}",
    re.I,
)
_EMPLOYER = _only(
    r"(?:current|present|latest|most recent|last)(?:(?:/| or )(?:previous|last|most recent))? "
    r"(?:company|employer|organi[sz]ation)(?: name)?|nykyinen työnantaja|nuvarande arbetsgivare|"
    r"aktueller arbeitgeber"
)
_ROLE = _only(
    r"(?:current|present|latest|most recent|last)(?:(?:/| or )(?:previous|last|most recent))? "
    r"(?:job |position |role )?(?:title|position|role|job)|nykyinen (?:tehtävä|työtehtävä|titteli)|"
    r"nuvarande (?:titel|roll)|aktuelle position"
)
# A tick that gives permission. There's nothing to answer, and it's theirs to give.
CONSENT = re.compile(
    r"^(?:i |hereby |\W)*(?:agree|accept|consent|confirm|certify|acknowledge|understand|declare|"
    r"have read|want to|would like to|give)\b|"
    r"^by (?:applying|submitting|clicking|checking|ticking)|"
    r"\bplease confirm (?:that )?you have\b|\bprivacy (?:policy|notice|statement)\b|\bgdpr\b|"
    r"\bterms (?:and conditions|of (?:use|service))\b|\bhave you (?:read|reviewed) (?:the|our)\b|"
    r"^(?:hyväksyn|suostun|annan (?:luvan|suostumukse\w+)|olen lukenut|"
    r"jag (?:godkänner|samtycker|har läst)|ich (?:stimme|bin|habe|willige))\b|"
    r"\btietosuoja\w*|\bdatenschutz\w*|\b(?:can|may) contact me\b|"
    r"\bsaa ottaa (?:minuun )?yhteyttä\b|"
    r"\bfår kontakta mig\b|\b(?:darf|dürfen) mich kontaktieren\b|"
    r"\b(?:integritets|personuppgifts)\w+",
    re.I,
)


def plain_label(said: str) -> str:
    """Without the star, "(required)" and a colon at the end."""
    said = re.sub(r"\s+", " ", said).strip()
    before = None
    while before != said:
        before = said
        said = re.sub(
            r"\s*(?:[*\u2731\u2217\ufe61\u273b:]+|[(\[]?(?:required|mandatory|optional|pakollinen|"
            r"vapaaehtoinen|valinnainen|obligatorisk\w*|valfri\w*|frivillig\w*|pflichtfeld|"
            r"erforderlich|freiwillig|if applicable|if any|if you have one)[)\]]|"
            r"(?<=[*\u2731?.]) ?(?:required|pakollinen|obligatorisk|pflichtfeld))$",
            "",
            said,
            flags=re.I,
        ).strip()
    return said


def sorted_out(fields: Sequence[Field], mine: Mine) -> list[Sorted]:
    return [_sort(field, mine) for field in fields]


def _sort(field: Field, mine: Mine) -> Sorted:
    if said := from_profile(field.asked, mine):
        return Sorted(field, "details", yours=said[0])
    if field.kind == "choice":
        return Sorted(field, "pick")
    if topic := only_they_know(field.question):
        return Sorted(field, "you", why=WHY_ONLY_YOU[topic])
    return Sorted(field, "write")


def from_profile(asked: str, mine: Mine) -> tuple[str | None] | None:
    """What to fill in, if a form asks for a detail. It can be one that the profile lacks."""
    label = plain_label(asked.replace("\u2019", "'")).rstrip("?. ")
    # "Location (City)"
    label = re.sub(r"\s*\([^()]{1,40}\)$", "", label)
    first, _, rest = (mine.name or "").rpartition(" ")
    for pattern, said in (
        (_FIRST, first or None),
        (_LAST, rest or None),
        (_NAME, mine.name),
        (_EMAIL, mine.email),
        (_PHONE, mine.phone),
        (_LINKEDIN, mine.link("linkedin.")),
        (_GITHUB, mine.link("github.", "gitlab.")),
        (_WEBSITE, mine.website),
        (_PLACE, mine.place_for(asked)),
        (_WHERE, mine.place_for(asked)),
        (_EMPLOYER, mine.employer),
        (_ROLE, mine.role),
    ):
        if pattern.fullmatch(label):
            return (said,)
    return None


def is_a_detail(asked: str) -> bool:
    return from_profile(asked, Mine()) is not None
