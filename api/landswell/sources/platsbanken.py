"""Platsbanken, the job site of Sweden's public employment service, through its JobStream.

https://jobstream.api.jobtechdev.se tells which ads are new, changed or gone since a moment, one
request a minute at most. An ad that reaches its last day ends without a word, so every ad says
when that is. The data is free to use (CC0).
"""

import re
from collections.abc import Mapping
from datetime import datetime, timedelta
from html import escape
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx

from landswell.ads.employer import without_legal_form
from landswell.sources.base import (
    SITES,
    EmploymentType,
    NormalizedJob,
    Reading,
    SourceError,
    WorkMode,
    ask,
    first_text,
    join_place,
)
from landswell.sources.text import employment_type_from, fold

STREAM = "https://jobstream.api.jobtechdev.se/stream"
AD_PAGE = "https://arbetsformedlingen.se/platsbanken/annonser"
# "Data/IT" in the service's own list of occupations
DATA_AND_IT = "apaJ_2ja_LuF"
NAME = SITES["platsbanken"]
# Its times come without a zone.
SWEDEN = ZoneInfo("Europe/Stockholm")

# Most ads stay up for a month or two. The first readings go this far back, a few days at a time.
FIRST = timedelta(days=60)
AT_ONCE = timedelta(days=5)
# Two readings overlap, so that nothing falls between them.
OVERLAP = timedelta(hours=3)

COUNTRIES = {
    "sverige": ("Sweden", "SE"),
    "norge": ("Norway", "NO"),
    "danmark": ("Denmark", "DK"),
    "finland": ("Finland", "FI"),
    "island": ("Iceland", "IS"),
    "estland": ("Estonia", "EE"),
    "lettland": ("Latvia", "LV"),
    "litauen": ("Lithuania", "LT"),
    "tyskland": ("Germany", "DE"),
    "polen": ("Poland", "PL"),
    "nederlanderna": ("Netherlands", "NL"),
    "belgien": ("Belgium", "BE"),
    "frankrike": ("France", "FR"),
    "spanien": ("Spain", "ES"),
    "portugal": ("Portugal", "PT"),
    "italien": ("Italy", "IT"),
    "irland": ("Ireland", "IE"),
    "storbritannien": ("United Kingdom", "GB"),
    "schweiz": ("Switzerland", "CH"),
    "osterrike": ("Austria", "AT"),
}
# "Hybridarbete", "Arbete på plats", "Distansarbete"
WORK_MODES: dict[str, WorkMode] = {"hybrid": "hybrid", "pa plats": "onsite", "distans": "remote"}


class Platsbanken:
    async def read(
        self,
        client: httpx.AsyncClient,
        read_to: datetime | None,
        now: datetime,
        known: Mapping[str, datetime],
    ) -> Reading:
        since = read_to - OVERLAP if read_to else now - FIRST
        until = min((read_to or since) + AT_ONCE, now)
        asked = {
            "date": _written(since),
            "updated-before-date": _written(until),
            "occupation-concept-id": DATA_AND_IT,
        }
        response = await ask(client, f"{STREAM}?{urlencode(asked)}", NAME)
        try:
            ads = response.json()
            gone = {str(ad["id"]) for ad in ads if ad.get("removed")}
            jobs = [job for ad in ads if not ad.get("removed") and (job := normalize(ad))]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise SourceError(f"{NAME} sent something we couldn't read.") from exc
        return Reading(jobs, gone, read_to=until, more=until < now)


def normalize(ad: dict[str, Any]) -> NormalizedJob | None:
    number, title = str(ad["id"]), first_text(ad.get("headline"))
    employer = ad.get("employer") or {}
    company = first_text(employer.get("name"), employer.get("workplace"))
    description = ad.get("description") or {}
    text = first_text(description.get("text_formatted")) or _as_html(description.get("text"))
    if not (title and company and text):
        return None
    how = ad.get("application_details") or {}
    page = f"{AD_PAGE}/{number}"
    hours, contract = _label(ad.get("working_hours_type")), _label(ad.get("employment_type"))
    places = [
        place
        for address in (ad.get("workplace_addresses") or [ad.get("workplace_address")])
        if (place := _place(address))
    ]
    deadline, last = _time(ad.get("application_deadline")), _time(ad.get("last_publication_date"))
    return NormalizedJob(
        source="platsbanken",
        external_id=number,
        title=title,
        url=page,
        apply_url=first_text(how.get("url")) or page,
        description_html=text + _how_to_apply(ad, how, text),
        # "Kaarnavene Labs AB (publ)"
        company_name=without_legal_form(re.sub(r"\s*\(publ\)$", "", company)),
        department=None,
        locations=list(dict.fromkeys(text for text, _ in places)),
        country_codes=list(dict.fromkeys(code for _, code in places if code)),
        work_mode=_work_mode(_label(ad.get("workplace_model"))),
        employment_type=_employment(title, hours, contract),
        published_at=_time(ad.get("publication_date")),
        closes_on=deadline.date() if deadline else None,
        ends_at=last,
        raw={
            "occupation": _label(ad.get("occupation")) or None,
            "employment_type": contract or None,
            "working_hours": hours or None,
            "duration": _label(ad.get("duration")) or None,
            "reference": first_text(how.get("reference")),
        },
    )


def _how_to_apply(ad: dict[str, Any], how: dict[str, Any], text: str) -> str:
    """What stands beside an ad there and not in it, in the words of an ad."""
    lines: list[str] = []
    if (email := first_text(how.get("email"))) and email.lower() not in text.lower():
        lines.append(f"Apply by email: {email}")
    if (reference := first_text(how.get("reference"))) and reference not in text:
        lines.append(f"Give this reference: {reference}")
    for person in ad.get("application_contacts") or []:
        name = first_text(person.get("name"))
        if name is None or name in text:
            continue
        ways = [name, *map(first_text, (person.get("email"), person.get("telephone")))]
        lines.append(f"Contact person: {', '.join(way for way in ways if way)}")
    if not lines:
        return ""
    return "<h3>How to apply</h3>" + "".join(f"<p>{escape(line)}</p>" for line in lines)


def _as_html(text: object) -> str | None:
    if not isinstance(text, str) or not text.strip():
        return None
    return "".join(
        f"<p>{escape(part.strip()).replace(chr(10), '<br>')}</p>"
        for part in text.replace("\r\n", "\n").split("\n\n")
        if part.strip()
    )


def _place(address: object) -> tuple[str, str | None] | None:
    """ "Göteborg, Sweden" and "SE"."""
    if not isinstance(address, dict):
        return None
    said = first_text(address.get("country")) or "Sverige"
    country, code = COUNTRIES.get(fold(said), (said, None))
    # Some addresses have neither a town nor a municipality.
    town = first_text(address.get("municipality"), address.get("city"), address.get("region"))
    return join_place(town, country), code


def _label(item: object) -> str:
    return first_text(item.get("label")) or "" if isinstance(item, dict) else ""


def _work_mode(said: str) -> WorkMode | None:
    return next((mode for word, mode in WORK_MODES.items() if word in fold(said)), None)


def _employment(title: str, hours: str, contract: str) -> EmploymentType | None:
    if kind := employment_type_from(title):
        return kind
    # "Tidsbegränsad anställning", next to "Tillsvidareanställning" and the like
    if "tidsbegransad" in fold(contract):
        return "contract"
    return {"heltid": "full_time", "deltid": "part_time"}.get(fold(hours))  # type: ignore[return-value]


def _time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=SWEDEN)


def _written(moment: datetime) -> str:
    return moment.astimezone(SWEDEN).strftime("%Y-%m-%dT%H:%M:%S")
