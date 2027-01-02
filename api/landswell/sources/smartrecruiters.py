"""SmartRecruiters job boards: careers.smartrecruiters.com/{company}, from its posting API.

The list comes without the ads, and each ad has an address of its own. For an employer that
SmartRecruiters doesn't know, the list is empty.
"""

import asyncio
from dataclasses import replace
from html import escape
from typing import Any
from urllib.parse import quote

import httpx

from landswell.sources.base import (
    Board,
    BoardNotFound,
    EmploymentType,
    NormalizedJob,
    SourceError,
    WorkMode,
    first_text,
    get,
    join_place,
    parse_time,
    without,
)
from landswell.sources.text import employment_type_from

API = "https://api.smartrecruiters.com/v1/companies"
PAGE = 100
AT_ONCE = 4
# More postings than any employer has whose board we'd read.
MOST = 5_000
EMPLOYMENT: dict[str, EmploymentType] = {
    "permanent": "full_time",
    "full-time": "full_time",
    "part-time": "part_time",
    "contract": "contract",
    "contractor": "contract",
    "temporary": "contract",
    "intern": "internship",
    "internship": "internship",
}
# What the job is goes before who the employer is, which is the same in each of its ads.
SECTIONS = ("jobDescription", "qualifications", "additionalInformation", "companyDescription")


class SmartRecruitersSource:
    ats = "smartrecruiters"

    def board_url(self, board: Board) -> str:
        return f"{API}/{quote(board.token, safe='')}/postings"

    async def fetch(self, client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]:
        """What the board lists, without the ads."""
        first, total = await self._page(client, board, 0)
        turns = asyncio.Semaphore(AT_ONCE)

        async def page(start: int) -> list[NormalizedJob]:
            async with turns:
                return (await self._page(client, board, start))[0]

        rest = await asyncio.gather(*map(page, range(PAGE, min(total, MOST), PAGE)))
        return [*first, *(job for jobs in rest for job in jobs)]

    async def _page(
        self, client: httpx.AsyncClient, board: Board, start: int
    ) -> tuple[list[NormalizedJob], int]:
        address = f"{self.board_url(board)}?limit={PAGE}&offset={start}"
        response = await get(client, address, board)
        try:
            answer = response.json()
            jobs = [
                self.normalize(posting, board)
                for posting in answer["content"]
                if posting.get("id") and first_text(posting.get("name"))
            ]
            return jobs, int(answer["totalFound"])
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise SourceError("SmartRecruiters sent something we couldn't read.") from exc

    async def open_ad(
        self, client: httpx.AsyncClient, board: Board, job: NormalizedJob
    ) -> NormalizedJob | None:
        """The same job with its ad, or None when it has gone in the meantime."""
        address = f"{self.board_url(board)}/{quote(job.external_id, safe='')}"
        try:
            response = await get(client, address, board)
        except BoardNotFound:
            return None
        try:
            posting = response.json()
            if posting.get("active") is False:
                return None
            sections = posting["jobAd"]["sections"]
            ad = "".join(_section(sections.get(name)) for name in SECTIONS)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise SourceError("SmartRecruiters sent something we couldn't read.") from exc
        return replace(
            job,
            url=first_text(posting.get("postingUrl")) or job.url,
            apply_url=first_text(posting.get("applyUrl")),
            description_html=ad,
            opened=True,
        )

    def normalize(self, posting: dict[str, Any], board: Board) -> NormalizedJob:
        title = posting["name"].strip()
        place = posting.get("location") or {}
        company = posting.get("company") or {}
        country = first_text(place.get("country"))
        work_mode: WorkMode | None = None
        if place.get("remote"):
            work_mode = "remote"
        elif place.get("hybrid"):
            work_mode = "hybrid"
        number = str(posting["id"])
        home = quote(first_text(company.get("identifier")) or board.token, safe="")
        kind = posting.get("typeOfEmployment") or {}
        # "Hyvinkää, , Finland" when the region isn't filled in
        whole = [part for part in str(place.get("fullLocation") or "").split(",") if part.strip()]
        text = join_place(*whole) or join_place(place.get("city"), place.get("region"))
        return NormalizedJob(
            source="smartrecruiters",
            external_id=number,
            title=title,
            url=f"https://jobs.smartrecruiters.com/{home}/{quote(number, safe='')}",
            company_name=first_text(company.get("name")),
            department=first_text(
                (posting.get("department") or {}).get("label"),
                (posting.get("function") or {}).get("label"),
            ),
            locations=[text] if text else [],
            country_codes=[country.upper()] if country else [],
            work_mode=work_mode,
            employment_type=employment_type_from(title)
            or EMPLOYMENT.get(str(kind.get("label")).lower())
            or EMPLOYMENT.get(str(kind.get("id")).lower()),
            language=first_text((posting.get("language") or {}).get("code")),
            published_at=parse_time(posting.get("releasedDate")),
            opened=False,
            # Neither the recruiter's name nor the employer's own fields
            raw=without(posting, "creator", "customField", "ref"),
        )


def _section(section: object) -> str:
    if not isinstance(section, dict):
        return ""
    text = first_text(section.get("text"))
    title = first_text(section.get("title"))
    return (f"<h3>{escape(title)}</h3>" if title else "") + text if text else ""
