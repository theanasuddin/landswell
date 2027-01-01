"""What the CV for a job begins from: someone's profile, or a version they keep for that kind of
work.

Nobody has to choose. The title of the ad says what kind of work it is, and a version says what
it's for. A version that's for something else never comes up by itself, however many skills it
shares with the ad, because then nobody could tell why it did.
"""

import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.cv.changes import Change, from_json
from landswell.db.models import Application, ApplicationCv, CvVersion, Job, JobRequirements
from landswell.reading.roles import closeness, roles_in

# From here on two kinds of work count as the same. "Software" in a title says backend as well.
SAME_WORK = 1.0


@dataclass(frozen=True)
class Start:
    """Where the CV for one job begins, and where it could."""

    # By name.
    versions: Sequence[CvVersion]
    # None is their profile.
    version: CvVersion | None
    # The one that's for this kind of work, and the kinds of work it is.
    fitting: CvVersion | None
    work: Sequence[str]


def changes_in(version: CvVersion) -> list[Change]:
    return [from_json(stored) for stored in version.changes]


async def versions_of(session: AsyncSession, user_id: uuid.UUID) -> Sequence[CvVersion]:
    result = await session.scalars(
        select(CvVersion)
        .where(CvVersion.user_id == user_id)
        .order_by(func.lower(CvVersion.name), CvVersion.created_at)
    )
    return result.all()


def work_of(job: Job, found: JobRequirements | None) -> tuple[str, ...]:
    """The kinds of work a job is. One that was added a moment ago hasn't been read yet."""
    return tuple(found.roles or ()) if found and found.roles else roles_in(job.title)


def best_for(versions: Iterable[CvVersion], work: Sequence[str]) -> CvVersion | None:
    """The version for this kind of work. Of several, the one for what the title names first, and
    then the one that's for little else."""
    found: list[tuple[int, float, int, CvVersion]] = []
    for version in versions:
        same = [(closeness(version.roles, [each]) or 0) >= SAME_WORK for each in work]
        if any(same):
            close = closeness(version.roles, work) or 0
            found.append((same.index(True), -close, len(version.roles), version))
    return min(found, key=lambda each: each[:3])[3] if found else None


async def start_of(
    session: AsyncSession, application: Application, row: ApplicationCv | None, work: Sequence[str]
) -> Start:
    versions = await versions_of(session, application.user_id)
    fitting = best_for(versions, work)
    if row:
        chosen = next((each for each in versions if each.id == row.version_id), None)
    else:
        # What went out already doesn't change because there's a new version.
        chosen = fitting if application.stage == "saved" else None
    return Start(versions, chosen, fitting, work)


async def stay_with_it(session: AsyncSession, application: Application) -> None:
    """From the day someone applies, the CV for that job goes on from what it began with."""
    if await session.get(ApplicationCv, application.id):
        return
    if not (versions := await versions_of(session, application.user_id)):
        return
    job = await session.get_one(Job, application.job_id)
    work = work_of(job, await session.get(JobRequirements, application.job_id))
    if version := best_for(versions, work):
        session.add(
            ApplicationCv(
                application_id=application.id,
                version_id=version.id,
                status="ready",
                changes=[],
                steps=[],
            )
        )
        await session.flush()


async def how_often(session: AsyncSession, user_id: uuid.UUID) -> Mapping[uuid.UUID, int]:
    """How many of someone's applications begin from each version."""
    versions = await versions_of(session, user_id)
    if not versions:
        return {}
    rows = await session.execute(
        select(Application.stage, Job, JobRequirements, ApplicationCv)
        .join(Job, Job.id == Application.job_id)
        .outerjoin(JobRequirements, JobRequirements.job_id == Job.id)
        .outerjoin(ApplicationCv, ApplicationCv.application_id == Application.id)
        .where(Application.user_id == user_id)
    )
    counts = {version.id: 0 for version in versions}
    for stage, job, found, row in rows:
        if row:
            used = row.version_id
        else:
            fitting = best_for(versions, work_of(job, found)) if stage == "saved" else None
            used = fitting.id if fitting else None
        if used is not None and used in counts:
            counts[used] += 1
    return counts
