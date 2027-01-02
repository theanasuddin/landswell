"""What ads ask for, kept in the memory of this process.

Scores, Insights and the agent's searches go through every open ad. What the ads ask for is by far
the most of what that takes out of the database, and it only changes when an ad is read again. So
it's fetched once and kept together with the time of that reading.
"""

from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import JobRequirements

# The columns of an `Ad` that come from reading it. Whatever is added here has to change together
# with `read_at`.
ASKS = (
    JobRequirements.roles,
    JobRequirements.seniority,
    JobRequirements.years,
    JobRequirements.must,
    JobRequirements.nice,
    JobRequirements.mentioned_skills,
    JobRequirements.languages,
    JobRequirements.degree,
    JobRequirements.salary,
)
# More than twice as many as there are open jobs. Each takes a few kilobytes.
MOST = 6_000

_kept: dict[int, tuple[datetime, Mapping[str, Any]]] = {}


async def what_they_ask(
    session: AsyncSession, readings: Iterable[tuple[int, datetime]]
) -> dict[int, Mapping[str, Any]]:
    """The ASKS of each job by its ID, for jobs and the time their ads were last read."""
    found: dict[int, Mapping[str, Any]] = {}
    missing: list[int] = []
    for job_id, read_at in readings:
        # To the end of the line, so that the ones nobody needs any more go first.
        known = _kept.pop(job_id, None)
        if known and known[0] == read_at:
            _kept[job_id] = known
            found[job_id] = known[1]
        else:
            missing.append(job_id)
    if missing:
        rows = await session.execute(
            select(JobRequirements.job_id, JobRequirements.read_at, *ASKS).where(
                JobRequirements.job_id.in_(missing)
            )
        )
        for job_id, read_at, *asks in rows:
            values = {column.key: value for column, value in zip(ASKS, asks, strict=True)}
            _kept[job_id] = (read_at, values)
            found[job_id] = values
        while len(_kept) > MOST:
            del _kept[next(iter(_kept))]
    return found
