"""Valtiolle.fi, where the Finnish state advertises, and Kuntarekry, where cities, towns and
wellbeing services counties do. Both run on the same service.

Its guide for employers says how to read a list of jobs as a feed: open the list and put
`format=xml` behind its address. The feed has whole ads, in pages of 48, and all that's open there.
So every reading goes through all of it, and keeps the few ads that are in software, data, AI and
IT. The guide, in Finnish, is at https://kuntarekry.fi/site/assets/files/157676/ and is called
kuntarekry_fi_tyonantajan_kayttoopas.pdf.
"""

import asyncio
import re
from collections.abc import Iterator, Mapping
from datetime import datetime, timedelta
from html import escape
from urllib.parse import urlencode

import httpx
from lxml.etree import LxmlError, XMLParser, _Element, fromstring, tostring

from landswell.reading.one_language import one_version
from landswell.reading.roles import is_tech
from landswell.reading.skills import find_skills
from landswell.sources.base import (
    SITES,
    EmploymentType,
    NormalizedJob,
    NotThere,
    Reading,
    Site,
    SourceError,
    WorkMode,
    ask,
    first_text,
    join_place,
    parse_time,
)
from landswell.sources.text import employment_type_from, fold, html_to_text

PAGE = 48
# Requests side by side, and a guard against a list without an end.
AT_ONCE = 3
MOST_PAGES = 90
# Kuntarekry has some 30 pages, so it's read twice a day and not every four hours.
REST = timedelta(hours=11)
# The list moves while it's being read, and an ad can slip through. It's gone when it has been
# missing for longer than the time between two readings.
MISSING = REST + timedelta(hours=3)

# The fields of work where a title alone may not tell: "Suunnittelija, materiaalihallinto".
_OUR_FIELDS = re.compile(r"\bICT\b|\bIT ?/|Tietohallinto|Tietoturva|Information security")
_ENOUGH_SKILLS = 3
# XML has no place for these, and texts that were pasted from elsewhere have them.
_CONTROL = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]")
# What stands beside an ad there, and the heading it gets in the ad.
_BESIDE = (
    ("salary", "Salary", "Palkkaus"),
    ("employmentduration", "Duration", "Työsuhteen kesto"),
    ("employmenttimeinfo", "Working hours", "Työaika"),
    ("workremoteinfo", "Remote work", "Etätyö"),
    ("contacts", "Contact", "Lisätietoja"),
)


class PublicSector:
    """One of the two. The pages in English show an ad's English version where there is one."""

    def __init__(self, site: Site, host: str) -> None:
        self.site: Site = site
        self.name = SITES[site]
        self.list = f"https://{host}/en/jobs/"

    async def read(
        self,
        client: httpx.AsyncClient,
        read_to: datetime | None,
        now: datetime,
        known: Mapping[str, datetime],
    ) -> Reading:
        there: set[str] = set()
        jobs: dict[str, NormalizedJob] = {}
        for first in range(1, MOST_PAGES + 1, AT_ONCE):
            pages = await asyncio.gather(
                *(self._page(client, number) for number in range(first, first + AT_ONCE))
            )
            for ad in (ad for page in pages for ad in page):
                number = _said(ad, "jobid")
                if number and number not in there:
                    there.add(number)
                    if job := self.normalize(ad):
                        jobs[number] = job
            if not all(pages):
                break
        if not there:
            # An empty list is a fault of theirs, or the feed has moved.
            raise SourceError(f"{self.name} sent a list without jobs.")
        missing = {number for number, seen in known.items() if number not in there}
        return Reading(
            list(jobs.values()),
            gone={number for number in missing if known[number] < now - MISSING},
            read_to=now,
            rest=REST,
        )

    async def _page(self, client: httpx.AsyncClient, number: int) -> list[_Element]:
        """The ads on one page. Behind the last one there's an empty list."""
        page = f"page{number}/" if number > 1 else ""
        asked = {"sort": "-changetime", "limit": PAGE, "format": "xml"}
        try:
            response = await ask(client, f"{self.list}{page}?{urlencode(asked)}", self.name)
        except NotThere:
            if number == 1:
                raise
            return []
        parser = XMLParser(recover=True, resolve_entities=False, no_network=True, load_dtd=False)
        try:
            root = fromstring(_CONTROL.sub(b"", response.content), parser)
        except LxmlError as exc:
            raise SourceError(f"{self.name} sent something we couldn't read.") from exc
        if root is None or root.tag != "jobs":
            raise SourceError(f"{self.name} sent something we couldn't read.")
        return root.findall("job")

    def normalize(self, ad: _Element) -> NormalizedJob | None:
        """The ad as a job, or None when it isn't one for us."""
        number, title, url = _said(ad, "jobid"), _said(ad, "jobtitle"), _said(ad, "url")
        company = first_text(_said(ad, "organisationalunit"), _said(ad, "organisation"))
        text = _inside(ad.find("jobdescription"))
        if not (number and title and url and company and text):
            return None
        field = _said(ad, "taskarea")
        if not (is_tech(title) or (_OUR_FIELDS.search(field or "") and _is_ours(text))):
            return None
        hours, contract = _said(ad, "employment"), _said(ad, "employmenttype")
        starts, ends = (parse_time(_said(ad, f"publicationtime{end}")) for end in ("start", "end"))
        unit = _said(ad, "organisation")
        return NormalizedJob(
            source=self.site,
            external_id=number,
            title=title,
            url=url,
            apply_url=url,
            description_html=text + "".join(_beside(ad, text)),
            company_name=company,
            department=unit if unit != company else None,
            locations=[
                join_place(town.strip(), "Finland")
                for town in re.split(r"[,;/]", _said(ad, "location") or "")
                if town.strip()
            ],
            country_codes=["FI"],
            work_mode=_work_mode(_said(ad, "workremoteparamname")),
            employment_type=_employment(title, hours, contract),
            # An ad without a date has the first day of 1970.
            published_at=starts if starts and starts.year > 2000 else None,
            closes_on=ends.date() if ends else None,
            ends_at=ends,
            raw={"field": field, "employment": hours, "contract": contract},
        )


def _said(ad: _Element, tag: str) -> str | None:
    child = ad.find(tag)
    return None if child is None else first_text("".join(child.itertext()))


def _inside(element: _Element | None) -> str:
    """The HTML in an element, whether it's written as text or as elements."""
    if element is None:
        return ""
    parts = [element.text or "", *(tostring(child, encoding="unicode") for child in element)]
    return "".join(parts).strip()


def _is_ours(text: str) -> bool:
    return len({found.skill.name for found in find_skills(html_to_text(text))}) >= _ENOUGH_SKILLS


def _beside(ad: _Element, text: str) -> Iterator[str]:
    finnish = one_version(text).language == "fi"
    for tag, in_english, in_finnish in _BESIDE:
        said = _said(ad, tag)
        if not said or said in text:
            continue
        if tag == "salary" and re.fullmatch(r"[\d\s.,\u2013-]+", said):
            # "3000 \u2013 3460": public employers pay by the month.
            said += " €/kk" if finnish else " €/month"
        yield f"<h3>{in_finnish if finnish else in_english}</h3><p>{escape(said)}</p>"


def _work_mode(said: str | None) -> WorkMode | None:
    """ "Osittainen etätyömahdollisuus", "Partial remote work possibility", "Ei etätyötä" """
    words = fold(said or "")
    if not words:
        return None
    if re.match(r"ei |no |not ", words):
        return "onsite"
    if re.search(r"osit|partial", words):
        return "hybrid"
    return "remote" if re.search(r"kokoaik|taysin|full", words) else None


def _employment(title: str, hours: str | None, contract: str | None) -> EmploymentType | None:
    if kind := employment_type_from(title):
        return kind
    words = fold(f"{hours or ''} {contract or ''} {title}")
    found: list[tuple[EmploymentType, str]] = [
        ("internship", r"harjoittel|trainee|internship"),
        ("contract", r"maaraaik|fixed term|temporary"),
        ("part_time", r"osa aika|part time"),
        ("full_time", r"kokoaika|full time|vakinainen|permanent"),
    ]
    return next((kind for kind, pattern in found if re.search(pattern, words)), None)
