"""A form that someone has copied from a page, or a few questions from it.

What a browser copies is the page line by line: names of fields, buttons, counters and the fine
print. A line counts as a question when it ends like one, when it tells people to write something,
or when it has the star of a field that has to be filled in.
"""

import re
from dataclasses import dataclass, field

from landswell.forms.limits import limit_in, only_a_limit
from landswell.forms.shapes import MOST_ASKED, MOST_FIELDS, MOST_OPTIONS, Field, Form, Kind
from landswell.forms.sorting import CONSENT, is_a_detail, plain_label
from landswell.forms.uploads import Uploads
from landswell.letters.wishes import wants_own_words

_STARS = "*\u2731\u2217\ufe61\u273b"
_REQUIRED = re.compile(
    rf"[{_STARS}]|[(\[](?:required|mandatory|pakollinen|obligatorisk\w*|pflichtfeld|erforderlich)"
    r"[)\]]",
    re.I,
)
_OPTIONAL = re.compile(
    r"[(\[](?:optional|if any|if applicable|vapaaehtoinen|valinnainen|valfri\w*|frivillig\w*|"
    r"freiwillig)[)\]]",
    re.I,
)
# What tells people to write something
_WRITE = re.compile(
    r"^(?:please |kindly |briefly |shortly |in your own words,? |ole hyvä ja |vänligen |bitte )*"
    r"(?:describe|tell|explain|share|outline|summari[sz]e|elaborate|"
    r"give (?:us )?(?:an?|one|two|some)|"
    r"list|name (?:an?|one|two|three)|write|introduce|walk us|show us|let us know|convince|"
    r"provide (?:an? )?(?:example|summary|description|overview|short|brief)|"
    r"what|why|how|which|when|where|who|"
    r"kerro\w*|kuvaile\w*|kuvaa\w*|perustele\w*|esittele\w*|selitä\w*|arvioi\w*|luettele\w*|mainitse\w*|"
    r"miksi|mitä|mikä|miten|millai\w+|mistä|milloin|kuinka|"
    r"berätta|beskriv|förklara|motivera|presentera|varför|vad|hur|vilk\w+|när|"
    r"beschreib\w*|erzähl\w*|erklär\w*|schildere?\w*|nenne\w*|begründe\w*|stelle?n? (?:dich|sie)|"
    r"warum|weshalb|wieso|was|wie|welche\w*|wann|wo)\b",
    re.I,
)
# Names of boxes that are a question all the same
_A_BOX = re.compile(
    r"(?:your )?motivation(?: for (?:applying|the (?:role|position)))?|"
    r"(?:additional|further|other) (?:information|comments?|notes?)|"
    r"(?:comments?|message)(?: to (?:the )?(?:hiring (?:team|manager)|recruiter|employer))?|"
    r"anything else.{0,80}|(?:about (?:you|yourself|me))|(?:short )?(?:introduction|summary|bio)|"
    r"(?:salary|pay|wage|notice period|start(?:ing)? date|availability).{0,60}|"
    r"palkka\w*.{0,60}|motivaatio|lisätieto\w*|vapaamuotoinen \w+|työskentelyn aloitus.{0,30}|"
    r"löne\w+.{0,40}|övrig(?:t| information)|gehalts\w+.{0,40}|eintritts\w+|kündigungsfrist",
    re.I,
)
# What a page has around its questions
_NOISE = re.compile(
    r"(?:attach|upload|dropbox|google drive|onedrive|enter manually|paste|browse|choose file|"
    r"no file (?:chosen|selected)|(?:or )?(?:drag|drop)\b.{0,80}|select(?: an? option)?|"
    r"select\.{2,}|select\u2026|choose|valitse|välj|auswählen|bitte wählen|"
    r"submit(?: (?:your )?application)?|apply(?: now| for this (?:job|role|position))?|send|save|"
    r"next|"
    r"back|previous|continue|cancel|close|lähetä(?: hakemus)?|seuraava|edellinen|tallenna|skicka|"
    r"nästa|senden|weiter|absenden|"
    r"apply with (?:linkedin|indeed|seek).{0,40}|powered by .{1,40}|create (?:a )?job alert|"
    r"(?:\W* ?)?(?:indicates a|=) ?required(?: field)?s?\W*|required fields?.{0,40}|"
    r"accepted file types.{0,160}|(?:max(?:imum)?\.? )?file size.{0,60}|pdf,? .{0,60}|"
    r"personal information|(?:application|hakemus)|henkilötiedot|personuppgifter|"
    r"\W*\d{0,3}\W*)",
    re.I,
)
_YES_NO = re.compile(
    r"(?:yes|no|kyllä|ei|ja|nej|nein|yes\s*/?\s*no|kyllä\s*/?\s*ei|ja\s*/?\s*(?:nej|nein)|"
    r"yes,? .{1,80}|no,? .{1,80}|n/a|prefer not to (?:say|answer)|i don't wish to answer)",
    re.I,
)
_TO_SELECT = re.compile(
    r"(?:please )?(?:select|choose|pick)\b.{0,40}|valitse.{0,40}|välj.{0,40}|"
    r"(?:bitte )?(?:aus)?wähl\w+.{0,40}",
    re.I,
)
_NUMBERED = re.compile(r"^(?:\d{1,2}[.)]|[-\u2022\u00b7])\s+(?=\S)")
_ONLY_A_STAR = re.compile(
    rf"[{_STARS}\s]+|\W*(?:required|pakollinen|obligatorisk|pflichtfeld)\W*", re.I
)
# Two of these after a question are what one picks from.
_MOST_LINES = 1_000
_LONGEST_OPTION = 60
_FEWEST_OPTIONS = 2
_LONGEST_LINE, _LONGEST_HINT = 900, 400


@dataclass
class _Found:
    asked: str
    required: bool | None
    max_chars: int | None
    hint: str = ""
    # The lines that came after it and aren't anything else
    after: list[str] = field(default_factory=list)
    to_pick: bool = False

    def as_field(self) -> Field:
        picks = self.to_pick or len(self.after) >= _FEWEST_OPTIONS
        kind: Kind = "choice" if picks else "long"
        return Field(
            asked=self.asked[:MOST_ASKED],
            hint=self.hint,
            kind=kind,
            required=self.required,
            max_chars=None if picks else self.max_chars,
            options=tuple(self.after[:MOST_OPTIONS]) if picks else (),
        )


def form_in(text: str) -> Form:
    found: list[_Found] = []
    uploads = Uploads()
    by_hand: str | None = None
    # Whether the lines that come now can belong to the last question.
    goes_on = False
    for line in _lines(text):
        label = plain_label(_NUMBERED.sub("", line))
        star = _REQUIRED.search(line) is not None
        required = True if star else False if _OPTIONAL.search(line) else None
        if by_hand is None and wants_own_words(line):
            by_hand = line[:MOST_ASKED]
            continue
        last = found[-1] if found and goes_on else None
        if limit := only_a_limit(line):
            if last:
                last.max_chars = last.max_chars or limit
        elif last and last.after and re.fullmatch(r"\W*\d{1,3}\W*", label):
            # "5+", after "0-1" and "2-4"
            last.after.append(label)
        elif _NOISE.fullmatch(label):
            if last and _TO_SELECT.fullmatch(label):
                last.to_pick = True
        elif last and _YES_NO.fullmatch(label):
            last.to_pick = True
            last.after.append(label)
        elif uploads.takes(label) or is_a_detail(label):
            goes_on = False
            if uploads.takes(label):
                uploads.add(label, required=star)
        elif CONSENT.search(label):
            goes_on = False
        elif _asks(line, label, star=star):
            known = next((each for each in found if each.asked == label), None)
            if known is None:
                found.append(_Found(label, required, limit_in(line)))
            goes_on = known is None
        elif last:
            if last.max_chars is None and (limit := limit_in(line)):
                last.max_chars = limit
            elif len(label) <= _LONGEST_OPTION and not label.endswith("."):
                last.after.append(label)
            elif not last.after and not last.hint and len(label) <= _LONGEST_HINT:
                # A sentence is an explanation.
                last.hint = label
            else:
                goes_on = False
    return Form(
        fields=tuple(each.as_field() for each in found[:MOST_FIELDS]),
        cv=uploads.cv,
        letter=uploads.letter,
        by_hand=by_hand,
    )


def _lines(text: str) -> list[str]:
    lines: list[str] = []
    for line in text.replace("\u00a0", " ").splitlines()[:_MOST_LINES]:
        line = re.sub(r"\s+", " ", line).strip()
        if not line.strip("-\u2022"):
            continue
        # A star on a line of its own belongs to the field above.
        if lines and _ONLY_A_STAR.fullmatch(line):
            lines[-1] += " *"
        else:
            lines.append(line[:_LONGEST_LINE])
    return lines


def _asks(line: str, label: str, *, star: bool) -> bool:
    if label.endswith("?"):
        return len(label) >= 5
    if _A_BOX.fullmatch(label):
        return True
    if _WRITE.match(label):
        # "What we offer" and "How we work" are headings.
        return star or len(label.split()) >= 5 or line.rstrip().endswith(":")
    return star and len(label.split()) <= 25
