"""The form behind an ad, from the job boards that let programs read theirs.

Greenhouse and Recruitee have it in the data they publish for career pages. A site of Teamtailor's
has it on a page of its own, which its robots.txt leaves open. Ashby keeps its forms behind an
address that it asks programs not to open, and Lever's pages say how AI systems may use them in
words that leave this open, so for those people copy and paste.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast
from urllib.parse import quote, urlsplit

import httpx

from landswell.core.outside import Outside
from landswell.forms.limits import limit_in
from landswell.forms.page import form_on
from landswell.forms.shapes import (
    A_LINE,
    MOST_ASKED,
    MOST_FIELDS,
    MOST_OPTIONS,
    Field,
    Form,
    Kind,
)
from landswell.forms.sorting import plain_label
from landswell.forms.uploads import Uploads
from landswell.letters.wishes import wants_own_words
from landswell.sources.base import Board, SourceError, get
from landswell.sources.greenhouse import HOSTS
from landswell.sources.text import html_to_text, unescape_html

SHARED = {"greenhouse": "Greenhouse", "recruitee": "Recruitee", "teamtailor": "Teamtailor"}
# An explanation longer than this is about more than the question.
_LONGEST_HINT = 500


@dataclass(frozen=True)
class Place:
    """Where a job's form is."""

    board: Board
    # The number or the name of the job there
    key: str
    # The ad's own page
    url: str


async def read_form(client: httpx.AsyncClient, outside: Outside, place: Place) -> Form | None:
    """Raises SourceError or CannotOpen when the board doesn't answer."""
    match place.board.ats:
        case "greenhouse":
            return await _greenhouse(client, place)
        case "recruitee":
            return await _recruitee(client, place)
        case "teamtailor":
            path = urlsplit(place.url)
            address = f"{path.scheme}://{path.netloc}{path.path.rstrip('/')}/applications/new"
            page = await outside.open(address)
            return form_on(page.content, page.charset)
        case _:
            return None


async def _asked(client: httpx.AsyncClient, url: str, board: Board) -> Mapping[str, Any]:
    response = await get(client, url, board)
    try:
        answer = response.json()
    except ValueError as exc:
        raise SourceError(f"{board.ats.title()} sent something we couldn't read.") from exc
    return cast(Mapping[str, Any], answer) if isinstance(answer, dict) else {}


# Greenhouse


_GREENHOUSE: Mapping[str, Kind] = {
    "input_text": "line",
    "textarea": "long",
    "multi_value_single_select": "choice",
    "multi_value_multi_select": "choice",
}


async def _greenhouse(client: httpx.AsyncClient, place: Place) -> Form | None:
    board = f"{HOSTS[place.board.region]}/v1/boards/{quote(place.board.token, safe='')}"
    url = f"{board}/jobs/{quote(place.key, safe='')}?questions=true"
    job = await _asked(client, url, place.board)
    fields: list[Field] = []
    uploads = Uploads()
    by_hand: str | None = None
    for question in job.get("questions") or []:
        label = _said(question.get("label"))
        required = bool(question.get("required"))
        # A place for a file comes with a box to paste its text into.
        places = {each.get("type"): each for each in question.get("fields") or []}
        if not label or not places:
            continue
        if "input_file" in places:
            uploads.add(plain_label(label), required=required)
            continue
        said, asked = next(iter(places.items()))
        kind = _GREENHOUSE.get(str(said))
        if kind is None:
            continue
        if by_hand is None and wants_own_words(label):
            by_hand = label
        options = [_said(each.get("label")) for each in asked.get("values") or []]
        hint = _said(question.get("description")) if kind != "choice" else ""
        fields.append(_field(label, hint, kind, required=required, options=options))
    return _whole(fields, uploads, by_hand)


# Recruitee


_RECRUITEE: Mapping[str, Kind] = {
    "string": "line",
    "text": "long",
    "number": "line",
    "date": "line",
    "salary": "line",
    "boolean": "choice",
    "single_choice": "choice",
    "multi_choice": "choice",
    "dropdown": "choice",
}


async def _recruitee(client: httpx.AsyncClient, place: Place) -> Form | None:
    url = f"https://{place.board.token}.recruitee.com/api/offers/"
    offers = (await _asked(client, url, place.board)).get("offers") or []
    offer = next(
        (each for each in offers if place.key in (str(each.get("id")), each.get("slug"))), None
    )
    if offer is None:
        return None
    fields: list[Field] = []
    uploads = Uploads()
    for name, label in (("options_cv", "CV"), ("options_cover_letter", "Cover letter")):
        if (room := offer.get(name)) in ("required", "optional"):
            uploads.add(label, required=room == "required")
    by_hand: str | None = None
    asked = sorted(offer.get("open_questions") or [], key=lambda each: each.get("position") or 0)
    for question in asked:
        label, kind = _said(question.get("body")), question.get("kind")
        required = bool(question.get("required"))
        if not label:
            continue
        if by_hand is None and wants_own_words(label):
            by_hand = label
        if kind == "file":
            uploads.add(plain_label(label), required=required)
        elif form_kind := _RECRUITEE.get(str(kind)):
            options = [
                _said(each.get("body")) for each in question.get("open_question_options") or []
            ]
            fields.append(_field(label, "", form_kind, required=required, options=options))
    return _whole(fields, uploads, by_hand)


# Both


def _field(label: str, hint: str, kind: Kind, *, required: bool, options: list[str]) -> Field:
    asked = plain_label(label)
    hint = hint if len(hint) <= _LONGEST_HINT and hint not in asked else ""
    limit = (limit_in(asked) or limit_in(hint)) if kind != "choice" else None
    if kind == "line":
        limit = min(limit or A_LINE, A_LINE)
    return Field(
        asked=asked[:MOST_ASKED],
        hint=hint,
        kind=kind,
        required=required,
        max_chars=limit,
        options=tuple(option[:200] for option in options[:MOST_OPTIONS] if option),
    )


def _whole(fields: list[Field], uploads: Uploads, by_hand: str | None) -> Form:
    return Form(
        fields=tuple(fields[:MOST_FIELDS]),
        cv=uploads.cv,
        letter=uploads.letter,
        files=tuple(uploads.others),
        by_hand=by_hand,
    )


def _said(text: object) -> str:
    """Boards put HTML into labels now and then."""
    if not isinstance(text, str):
        return ""
    plain = html_to_text(unescape_html(text)) if re.search(r"[<&]", text) else text
    return re.sub(r"\s+", " ", plain).strip()
