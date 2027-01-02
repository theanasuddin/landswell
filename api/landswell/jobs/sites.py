"""Reading a job site, where many employers advertise.

From abroad only ads in English come in. The free database has room for some five thousand open
jobs, and an ad in Swedish on such a site nearly always asks for Swedish too. The sites of the
Finnish public sector have few ads in our fields, and most are in Finnish, so those come in as well.
"""

import logging
from datetime import UTC, datetime, timedelta
from typing import cast

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import Company, Job, JobPosting
from landswell.jobs.ingest import Changes, IngestResult, ingest_board
from landswell.reading.one_language import one_version
from landswell.sources.base import NormalizedJob, Site
from landswell.sources.registry import reader_of

log = logging.getLogger(__name__)

# Open jobs that one site may have here.
MOST_JOBS = 1_500
LANGUAGES: dict[str, frozenset[str]] = {
    "valtiolle": frozenset({"en", "fi"}),
    "kuntarekry": frozenset({"en", "fi"}),
}
# While there's more to read, the next reading comes this soon. Platsbanken allows one a minute.
SOON = timedelta(seconds=90)


async def read_site(
    session: AsyncSession, client: httpx.AsyncClient, site: Company, now: datetime | None = None
) -> IngestResult:
    """Bring in what's new on it since the last time. The caller commits."""
    now = now or datetime.now(UTC)
    known = await _known(session, site)
    reading = await reader_of(cast(Site, site.ats)).read(client, site.read_to, now, known)
    wanted = [job for job in reading.jobs if can_be_read(job)]
    # An ad that isn't wanted any more goes, like one that was taken down.
    gone = reading.gone | {job.external_id for job in reading.jobs} - {
        job.external_id for job in wanted
    }
    jobs = await _that_fit(session, site, wanted)
    result = await ingest_board(session, site, jobs, changes=Changes(gone), now=now)
    await session.execute(
        update(JobPosting)
        .where(JobPosting.source == site.ats, JobPosting.external_id.in_(reading.still_up))
        .values(read_at=now, last_seen_at=now)
        .execution_options(synchronize_session=False)
    )
    site.read_to = reading.read_to
    if reading.more:
        site.next_fetch_at = now + SOON
    elif reading.rest:
        site.next_fetch_at = now + reading.rest
    return result


async def _known(session: AsyncSession, site: Company) -> dict[str, datetime]:
    """Its ads that we have, with when each was up the last time we looked."""
    rows = await session.execute(
        select(JobPosting.external_id, JobPosting.read_at).where(
            JobPosting.source == site.ats, JobPosting.closed_at.is_(None)
        )
    )
    return {number: read_at for number, read_at in rows if read_at}


def can_be_read(job: NormalizedJob) -> bool:
    """Whether the ad, or one of its versions, is in a language that we take from its site."""
    wanted = LANGUAGES.get(job.source, frozenset({"en"}))
    return one_version(job.description_html).language in wanted


async def _that_fit(
    session: AsyncSession, site: Company, jobs: list[NormalizedJob]
) -> list[NormalizedJob]:
    """Those we have already, and as many new ones as there's room for, the newest first."""
    known = set(
        await session.scalars(
            select(JobPosting.external_id).where(
                JobPosting.source == site.ats,
                JobPosting.external_id.in_([job.external_id for job in jobs]),
            )
        )
    )
    open_now = await session.scalar(
        select(func.count())
        .select_from(Job)
        .where(Job.company_id == site.id, Job.closed_at.is_(None))
    )
    room = max(0, MOST_JOBS - (open_now or 0))
    long_ago = datetime.min.replace(tzinfo=UTC)
    new = [job for job in jobs if job.external_id not in known]
    new.sort(key=lambda job: job.published_at or long_ago, reverse=True)
    if len(new) > room:
        log.warning("%s: no room for %s jobs", site.name, len(new) - room)
    return [job for job in jobs if job.external_id in known] + new[:room]
