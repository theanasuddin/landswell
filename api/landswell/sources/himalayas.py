"""Himalayas, a site with remote jobs, through its public API: https://himalayas.app/api.

Its search takes a country and returns the jobs that people there may apply to, those open to the
whole world included. There's no way to ask for a kind of work, so we ask for the usual titles one
by one. An ad can be taken down before its last day, and only its own address tells.

The terms: every job links to Himalayas and names it as the source, its link for applying stays as
it is, and the ads go to no other job board and into no structured data for search engines.
"""

import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx

from landswell.reading.roles import is_tech
from landswell.sources.base import (
    SITES,
    EmploymentType,
    NormalizedJob,
    NotThere,
    Reading,
    SourceError,
    ask,
    first_text,
)
from landswell.sources.locations import EUROPE, country_name, place
from landswell.sources.text import employment_type_from

SEARCH = "https://himalayas.app/jobs/api/search"
ONE_JOB = "https://himalayas.app/jobs/api/companies/{}/jobs/{}"
NAME = SITES["himalayas"]
# Where the people are who use Landswell.
COUNTRY = "FI"
TITLES = (
    *("software engineer", "backend developer", "frontend developer", "full stack developer"),
    *("mobile developer", "data engineer", "data scientist", "data analyst"),
    *("machine learning engineer", "ai engineer", "devops engineer", "security engineer"),
    "qa engineer",
)
# Pages of 20 for each title, the newest first. Later readings stop at what they had before.
MOST_PAGES = 3
OVERLAP = timedelta(days=1)
# Ads that we have and look at again in one reading, and requests side by side.
LOOK_AGAIN = 20
AT_ONCE = 3
# From this many countries in Europe on, a job is open to all of it.
ALL_OF_EUROPE = 20

EMPLOYMENT: dict[str, EmploymentType] = {
    "full time": "full_time",
    "part time": "part_time",
    "contractor": "contract",
    "temporary": "contract",
    "intern": "internship",
}
PER = {"annual": "year", "monthly": "month", "daily": "day", "hourly": "hour"}


class Himalayas:
    async def read(
        self,
        client: httpx.AsyncClient,
        read_to: datetime | None,
        now: datetime,
        known: Mapping[str, datetime],
    ) -> Reading:
        turns = asyncio.Semaphore(AT_ONCE)
        since = read_to - OVERLAP if read_to else datetime.min.replace(tzinfo=UTC)

        async def newest(title: str) -> list[NormalizedJob]:
            async with turns:
                return await _search(client, title, since)

        # One job comes up under several titles.
        found = {job.external_id: job for jobs in await asyncio.gather(*map(newest, TITLES))
                 for job in jobs}  # fmt: skip
        reading = Reading([job for job in found.values() if is_tech(job.title)], read_to=now)

        async def still_there(number: str) -> None:
            async with turns:
                try:
                    await ask(client, ONE_JOB.format(*number.split("/")), NAME)
                    reading.still_up.add(number)
                except NotThere:
                    reading.gone.add(number)
                except SourceError:
                    pass  # It gets its turn again.

        longest_ago = sorted(known.keys() - found.keys(), key=lambda number: known[number])
        await asyncio.gather(*map(still_there, longest_ago[:LOOK_AGAIN]))
        return reading


async def _search(client: httpx.AsyncClient, title: str, since: datetime) -> list[NormalizedJob]:
    found: list[NormalizedJob] = []
    for page in range(1, MOST_PAGES + 1):
        asked = {"q": title, "country": COUNTRY, "sort": "recent", "page": page}
        response = await ask(client, f"{SEARCH}?{urlencode(asked)}", NAME)
        try:
            jobs = [job for each in response.json()["jobs"] if (job := normalize(each))]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise SourceError(f"{NAME} sent something we couldn't read.") from exc
        found += jobs
        if not jobs or any(job.published_at and job.published_at < since for job in jobs):
            break
    return found


def normalize(job: dict[str, Any]) -> NormalizedJob | None:
    page, title = first_text(job.get("guid")), first_text(job.get("title"))
    company, text = first_text(job.get("companyName")), first_text(job.get("description"))
    parts = urlsplit(page or "").path.strip("/").split("/")
    if not (page and title and company and text and len(parts) == 4):
        return None
    _, who, _, which = parts
    places, codes = _places([str(each) for each in job.get("locationRestrictions") or []])
    kind = str(job.get("employmentType") or "").lower()
    return NormalizedJob(
        source="himalayas",
        external_id=f"{who}/{which}",
        title=title,
        url=page,
        apply_url=first_text(job.get("applicationLink")) or page,
        description_html=text,
        company_name=company,
        locations=places,
        country_codes=codes,
        work_mode="remote",
        employment_type=employment_type_from(title) or EMPLOYMENT.get(kind),
        published_at=_moment(job.get("pubDate")),
        ends_at=_moment(job.get("expiryDate")),
        salary=_salary(job),
        raw={"categories": job.get("categories") or [], "seniority": job.get("seniority") or []},
    )


def _places(countries: list[str]) -> tuple[list[str], list[str]]:
    """What to show, and the codes of the countries: 52 names become "Europe"."""
    if not countries:
        return ["Worldwide"], []
    codes = place(countries).countries
    here = [code for code in codes if code in EUROPE]
    if len(here) >= ALL_OF_EUROPE:
        return ["Europe"], []
    here.sort(key=lambda code: code != COUNTRY)
    return [country_name(code) for code in here or codes[:3]], here or codes


def _salary(job: dict[str, Any]) -> dict[str, Any] | None:
    low, high = (_amount(job.get(name)) for name in ("minSalary", "maxSalary"))
    currency, per = job.get("currency"), PER.get(str(job.get("salaryPeriod")))
    if not (low or high) or not per or not isinstance(currency, str) or len(currency) != 3:
        return None
    return {"low": low, "high": high, "currency": currency.upper(), "per": per, "text": ""}


def _amount(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) and value > 0 else None


def _moment(value: object) -> datetime | None:
    """They send seconds."""
    return datetime.fromtimestamp(value, UTC) if isinstance(value, int | float) else None
