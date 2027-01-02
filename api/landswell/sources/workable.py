"""Workable job boards: apply.workable.com/{company}, read from the data that careers pages
show in their widget."""

from typing import Any
from urllib.parse import quote

import httpx

from landswell.sources.base import (
    Board,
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

_WORKPLACES: dict[str, WorkMode] = {"on_site": "onsite", "hybrid": "hybrid", "remote": "remote"}


class WorkableSource:
    ats = "workable"

    def board_url(self, board: Board) -> str:
        token = quote(board.token, safe="")
        return f"https://apply.workable.com/api/v1/widget/accounts/{token}?details=true"

    async def fetch(self, client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]:
        response = await get(client, self.board_url(board), board)
        try:
            answer = response.json()
            offers, company = answer["jobs"], first_text(answer.get("name"))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise SourceError("Workable sent something we couldn't read.") from exc
        # A job with several places can be in the list once for each of them.
        jobs: dict[str, NormalizedJob] = {}
        for offer in offers:
            if not first_text(offer.get("shortcode")) or not first_text(offer.get("title")):
                continue
            job = self.normalize(offer, company)
            if seen := jobs.get(job.external_id):
                seen.locations = list(dict.fromkeys([*seen.locations, *job.locations]))
                seen.country_codes = list(dict.fromkeys([*seen.country_codes, *job.country_codes]))
            else:
                jobs[job.external_id] = job
        return list(jobs.values())

    def normalize(self, offer: dict[str, Any], company: str | None) -> NormalizedJob:
        title = offer["title"].strip()
        places = [place for place in offer.get("locations") or [] if isinstance(place, dict)]
        # Those an employer doesn't show on its own page are left out here too.
        shown = [place for place in places if not place.get("hidden")] or places or [offer]
        mode = _WORKPLACES.get(str(offer.get("workplace_type") or offer.get("workplace")))
        code = offer["shortcode"].strip()
        return NormalizedJob(
            source="workable",
            external_id=code,
            title=title,
            url=first_text(offer.get("url")) or f"https://apply.workable.com/j/{code}",
            apply_url=first_text(offer.get("application_url")),
            description_html=first_text(offer.get("full_description"), offer.get("description"))
            or "",
            company_name=company,
            department=first_text(offer.get("department")),
            locations=list(dict.fromkeys(filter(None, map(_place, shown)))),
            country_codes=[
                str(place["countryCode"]).upper() for place in shown if place.get("countryCode")
            ],
            work_mode="remote" if offer.get("telecommuting") else mode,
            employment_type=employment_type_from(title, first_text(offer.get("employment_type"))),
            published_at=parse_time(offer.get("published_on") or offer.get("created_at")),
            raw=without(offer, "description", "full_description"),
        )


def _place(place: dict[str, Any]) -> str:
    region = place.get("region") or place.get("state")
    return join_place(place.get("city"), region, place.get("country"))
