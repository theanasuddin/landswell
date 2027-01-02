"""Reading a whole board: what it lists, and then the ads one by one where the list comes without
them."""

import asyncio
import logging
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import httpx

from landswell.reading.roles import is_tech
from landswell.sources.base import Board, NormalizedJob, OpensAds, SourceError
from landswell.sources.locations import place_job
from landswell.sources.registry import source_for
from landswell.sources.urls import job_key

log = logging.getLogger(__name__)

# Ads opened in one reading of a board, and at a time. What's left waits for the next reading.
MOST_ADS = 120
AT_ONCE = 6
# An ad that we've opened is opened again after this long, because employers change them.
AGAIN = timedelta(days=1)


@dataclass(frozen=True)
class Before:
    """What we know of a board from the last time."""

    # When each of its ads was last opened, by the board's own ID.
    read_at: Mapping[str, datetime] = field(default_factory=dict[str, datetime])
    # Jobs that stay whatever they are and wherever, because somebody has them on their board.
    kept: Collection[str] = frozenset()
    # True for an employer with more jobs than we have room for.
    tech_only: bool = False


NOTHING = Before()


async def listed_on(client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]:
    """What the board lists. Some of them may come without their ads."""
    return await source_for(board.ats).fetch(client, board)


async def with_ads(
    client: httpx.AsyncClient,
    board: Board,
    jobs: list[NormalizedJob],
    before: Before = NOTHING,
    *,
    wanted: str | None = None,
    now: datetime | None = None,
) -> list[NormalizedJob]:
    """The jobs on a board that we keep, with their ads. `wanted` is the key of a job that someone
    asks for, so it's among them whatever it is."""
    asked = {job.external_id for job in jobs if wanted and job_key(job) == wanted}
    asked |= set(before.kept)
    if before.tech_only:
        jobs = [job for job in jobs if job.external_id in asked or is_tech(job.title)]
    source = source_for(board.ats)
    if not isinstance(source, OpensAds):
        return jobs
    here = [job for job in jobs if job.external_id in asked or for_europe(job)]
    return await _opened(client, board, source, here, before, asked, now or datetime.now(UTC))


def for_europe(job: NormalizedJob) -> bool:
    placement = place_job(job.locations, job.country_codes, job.title)
    return placement.scope(job.work_mode == "remote") != "outside"


async def _opened(
    client: httpx.AsyncClient,
    board: Board,
    source: OpensAds,
    jobs: list[NormalizedJob],
    before: Before,
    asked: Collection[str],
    now: datetime,
) -> list[NormalizedJob]:
    long_ago = datetime.min.replace(tzinfo=UTC)
    due = [job for job in jobs if before.read_at.get(job.external_id, long_ago) < now - AGAIN]
    # What someone asks for goes first, then what's new, then what we opened longest ago.
    due.sort(
        key=lambda job: (
            job.external_id not in asked or job.external_id in before.read_at,
            before.read_at.get(job.external_id, long_ago),
        )
    )
    if len(due) > MOST_ADS:
        log.info("%s %s: %s ads wait for later", board.system, board.token, len(due) - MOST_ADS)
    turns = asyncio.Semaphore(AT_ONCE)

    async def ad_of(job: NormalizedJob) -> NormalizedJob | SourceError | None:
        async with turns:
            try:
                return await source.open_ad(client, board, job)
            except SourceError as exc:
                return exc

    answers = await asyncio.gather(*map(ad_of, due[:MOST_ADS]))
    problems = [answer for answer in answers if isinstance(answer, SourceError)]
    if problems and len(problems) == len(answers):
        raise problems[0]
    found = {job.external_id: answer for job, answer in zip(due, answers, strict=False)}
    read: list[NormalizedJob] = []
    for job in jobs:
        answer = found.get(job.external_id, job)
        if isinstance(answer, SourceError):
            if job.external_id in asked and job.external_id not in before.read_at:
                raise answer
            answer = job
        # A new one that hasn't been opened yet has no ad to show.
        if answer is not None and (answer.opened or job.external_id in before.read_at):
            read.append(answer)
    return read
