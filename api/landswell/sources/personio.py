"""Personio job boards: {company}.jobs.personio.de, from the XML behind them.

Each language has an XML of its own. A job whose ad isn't written in that language is in it all
the same, only without the ad.
"""

from html import escape
from xml.etree.ElementTree import Element

import httpx
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from landswell.sources.base import (
    Board,
    EmploymentType,
    NormalizedJob,
    SourceError,
    first_text,
    get,
    parse_time,
)
from landswell.sources.text import employment_type_from, work_mode_from

EMPLOYMENT: dict[str, EmploymentType] = {
    "intern": "internship",
    "trainee": "internship",
    "working_student": "part_time",
    "freelance": "contract",
    "fixed_term": "contract",
    "temporary": "contract",
}
SCHEDULE: dict[str, EmploymentType] = {
    "full-time": "full_time",
    "full-or-part-time": "full_time",
    "part-time": "part_time",
}
# English first, because most people here can read it. None is the language of the board itself.
LANGUAGES: tuple[str | None, ...] = ("en", None, "de")


class PersonioSource:
    ats = "personio"

    def board_url(self, board: Board) -> str:
        return f"https://{board.token}.jobs.personio.de/xml"

    async def fetch(self, client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]:
        jobs: dict[str, NormalizedJob] = {}
        for language in LANGUAGES:
            for job in await self._in(client, board, language):
                known = jobs.get(job.external_id)
                if known is None or (job.description_html and not known.description_html):
                    jobs[job.external_id] = job
            if all(job.description_html for job in jobs.values()):
                break
        return list(jobs.values())

    async def _in(
        self, client: httpx.AsyncClient, board: Board, language: str | None
    ) -> list[NormalizedJob]:
        url = self.board_url(board) + (f"?language={language}" if language else "")
        response = await get(client, url, board)
        try:
            root = ElementTree.fromstring(response.content)
        except (ElementTree.ParseError, DefusedXmlException) as exc:
            raise SourceError("Personio sent something we couldn't read.") from exc
        return [
            self.normalize(position, board, language)
            for position in root.iter("position")
            if _text(position, "id") and _text(position, "name")
        ]

    def normalize(self, position: Element, board: Board, language: str | None) -> NormalizedJob:
        number, title = _text(position, "id") or "", _text(position, "name") or ""
        offices = [_text(position, "office")]
        offices += [first_text(each.text) for each in position.iterfind("additionalOffices/office")]
        places = list(dict.fromkeys(place for place in offices if place))
        return NormalizedJob(
            source="personio",
            external_id=number,
            title=title,
            url=f"https://{board.token}.jobs.personio.de/job/{number}",
            apply_url=_text(position, "applyUrl"),
            description_html=_ad(position),
            department=_text(position, "department"),
            locations=places,
            work_mode=work_mode_from(title, *places),
            employment_type=employment_type_from(title)
            or EMPLOYMENT.get(_text(position, "employmentType") or "")
            or SCHEDULE.get(_text(position, "schedule") or ""),
            language=language,
            published_at=parse_time(_text(position, "createdAt")),
            raw={
                child.tag: child.text.strip()
                for child in position
                if child.text and child.text.strip()
            },
        )


def _text(element: Element, tag: str) -> str | None:
    child = element.find(tag)
    return first_text(child.text if child is not None else None)


def _ad(position: Element) -> str:
    parts: list[str] = []
    for part in position.iterfind("jobDescriptions/jobDescription"):
        text, heading = _text(part, "value"), _text(part, "name")
        if text:
            parts.append((f"<h3>{escape(heading)}</h3>" if heading else "") + text)
    return "".join(parts)
