"""One opening that stands in several places: on the employer's own board and on a job site.

It's one job here. The employer's own ad stays if there is one, and the other places become links
on it. Two ads are of the same opening when one links to the other, or when the employer, the title
and a place are the same and the ads are much alike.
"""

from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from sqlalchemy import and_, exists, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from landswell.db.models import IS_SITE, Company, Job, JobPosting
from landswell.employers.names import key_for
from landswell.jobs.watchlist import teamtailor_hosts
from landswell.sources.base import NormalizedJob
from landswell.sources.text import fold
from landswell.sources.urls import canonical_url, parse_job_url

# Employers shorten an ad for a job site, or put more about themselves in front of it.
ALIKE = 0.6


@dataclass(frozen=True)
class _Place:
    """A job somewhere else, with what's needed to recognise it."""

    job_id: int
    towns: frozenset[str]


class Elsewhere:
    """The open jobs that stand in other places than the one being read."""

    def __init__(
        self, places: dict[tuple[str, str], list[_Place]], links: dict[tuple[str, str], int]
    ) -> None:
        self._places = places
        self._links = links

    @classmethod
    async def read(
        cls, session: AsyncSession, company: Company, *, only_sites: bool
    ) -> "Elsewhere":
        """`only_sites` is for an employer's own board, which has nothing in common with those of
        other employers."""
        wanted = [
            Job.closed_at.is_(None),
            Job.added_by.is_(None),
            Job.company_id != company.id,
        ]
        if only_sites:
            wanted.append(Job.company_id.in_(select(Company.id).where(IS_SITE)))
        rows = await session.execute(
            select(
                Job.id, Job.title, Job.company_name, Job.cities, Job.location_text, Job.url,
                Job.apply_url,
            ).where(and_(*wanted))
        )  # fmt: skip
        places = defaultdict[tuple[str, str], list[_Place]](list)
        links = dict[tuple[str, str], int]()
        for job_id, title, name, cities, said, url, apply_url in rows:
            towns = _towns(cities, (said or "").split("; "))
            places[key_for(name), fold(title)].append(_Place(job_id, towns))
            for link in _marks(title, url, apply_url):
                links.setdefault(link, job_id)
        return cls(places, links)

    async def find(
        self, session: AsyncSession, job: NormalizedJob, name: str, text: str, cities: list[str]
    ) -> Job | None:
        for link in _marks(job.title, job.url, job.apply_url):
            if (job_id := self._links.get(link)) and (row := await session.get(Job, job_id)):
                return row
        towns = _towns(cities, job.locations)
        for place in self._places.get((key_for(name), fold(job.title)), ()):
            if towns and place.towns and not towns & place.towns:
                continue
            theirs = await session.scalar(
                select(Job.description_text).where(Job.id == place.job_id)
            )
            if theirs is not None and _alike(theirs, text):
                return await session.get(Job, place.job_id)
        return None


def _towns(cities: Iterable[str], said: Iterable[str]) -> frozenset[str]:
    """Where it is, also in a town that we don't know: "Kiruna, Sweden". Empty when nobody says."""
    known = frozenset(cities)
    return known or frozenset(fold(place.partition(",")[0]) for place in said if "," in place)


def _marks(title: str, *links: str | None) -> Iterable[tuple[str, str]]:
    """What tells a job by its address. On a job board that we know, each has an ID of its own.
    Anywhere else the title has to be the same too, as the address can be that of a list."""
    for link in links:
        if not link or not link.lower().startswith(("https://", "http://")):
            continue
        if known := parse_job_url(link, teamtailor_hosts()):
            yield f"{known.board.ats}:{known.board.token.lower()}", known.key
        elif urlsplit(link).path.strip("/"):
            yield canonical_url(link), fold(title)


def _alike(first: str, second: str) -> bool:
    a, b = fold(first)[:3000], fold(second)[:3000]
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    return matcher.quick_ratio() >= ALIKE and matcher.ratio() >= ALIKE


async def hand_over(session: AsyncSession, job_ids: Collection[int]) -> None:
    """Jobs that have gone from the site we had them from, and still stand on another one."""
    if not job_ids:
        return
    theirs = aliased(JobPosting)
    here = exists().where(
        theirs.job_id == Job.id, theirs.company_id == Job.company_id, theirs.closed_at.is_(None)
    )
    rows = await session.execute(
        select(Job.id, JobPosting.company_id, JobPosting.url, JobPosting.apply_url)
        .join(JobPosting, and_(JobPosting.job_id == Job.id, JobPosting.closed_at.is_(None)))
        .join(Company, Company.id == Job.company_id)
        # An employer who takes a job down has filled it, whatever a job site says.
        .where(Job.id.in_(job_ids), Job.closed_at.is_(None), IS_SITE, ~here)
        .order_by(Job.id, JobPosting.first_seen_at)
        .ext(distinct_on(Job.id))
    )
    for job_id, company_id, url, apply_url in rows.all():
        await session.execute(
            update(Job)
            .where(Job.id == job_id)
            .values(
                company_id=company_id, url=url, apply_url=apply_url,
                canonical_url=canonical_url(url),
            )
            .execution_options(synchronize_session=False)
        )  # fmt: skip
