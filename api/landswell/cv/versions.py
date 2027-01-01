"""Several versions of someone's CV: one for backend jobs, one for data jobs.

A version is kept as a list of changes to the profile. So a new job or a corrected date on the
profile is in every version at once, and a version only says what's different in it.
"""

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.cv.by_hand import NoSuchChange, instead, relisted, reworded, taken_off
from landswell.cv.changes import Change, TextKind, as_json, from_json, place_of
from landswell.cv.document import Cv, compose
from landswell.cv.layers import at_home, carried, lines_said, together
from landswell.cv.rules import Asked, orders_for
from landswell.cv.skills import best_of
from landswell.cv.starts import changes_in, start_of, versions_of, work_of
from landswell.cv.store import NoSuchVersion
from landswell.db.models import (
    Application,
    ApplicationCv,
    CvVersion,
    Job,
    JobRequirements,
    Profile,
)
from landswell.db.repositories import get_preferences
from landswell.jobs.search import of_kinds
from landswell.profile.store import ProfileParts, read_parts

MOST_VERSIONS = 8
# What a kind of work asks for, by the share of its open jobs that do. Of fewer jobs than this,
# one or two would decide it.
ENOUGH_JOBS = 8
OFTEN, NOW_AND_THEN, AT_TIMES = 0.3, 0.12, 0.05


class NameTaken(Exception):
    """They have a version with this name."""


class TooManyVersions(Exception):
    """Nobody keeps an eye on more than this."""


class TooFewJobs(Exception):
    """Too few jobs of this kind are open to tell what they ask for."""


@dataclass(frozen=True)
class VersionLook:
    """A version as it is now."""

    version: CvVersion
    # With every change in its place, and the way it goes out.
    marked: Cv
    final: Cv
    changes: Sequence[Change]
    skills_left_out: int


async def find(
    session: AsyncSession, user_id: uuid.UUID, version_id: uuid.UUID, *, to_change: bool = False
) -> CvVersion:
    query = select(CvVersion).where(CvVersion.id == version_id, CvVersion.user_id == user_id)
    if to_change:
        query = query.with_for_update().execution_options(populate_existing=True)
    if (version := await session.scalar(query)) is None:
        raise NoSuchVersion
    return version


async def look(session: AsyncSession, version: CvVersion) -> VersionLook:
    profile, parts = await _profile_of(session, version)
    design = (await get_preferences(session, version.user_id)).document_design
    changes = at_home(changes_in(version), profile, parts)
    skills = next((change.after for change in changes if change.kind == "skills"), ())

    def cv(*, marked: bool) -> Cv:
        found = compose(
            profile, parts, changes, marked=marked,
            language=design.get("language"), called=design.get("called"),
            dates=design.get("dates"),
        )  # fmt: skip
        # Of those they've put in order, the first ones are what this version is about.
        return replace(found, asked=tuple(name for name in skills if name in found.skills))

    marked = cv(marked=True)
    on_paper = best_of(marked, design.get("most_skills"))
    by_id = {change.id: change for change in changes}
    return VersionLook(
        version=version,
        marked=replace(marked, skills=on_paper),
        final=cv(marked=False),
        changes=[by_id[each] for each in marked.changes],
        skills_left_out=len(marked.skills) - len(on_paper),
    )


async def _profile_of(session: AsyncSession, version: CvVersion) -> tuple[Profile, ProfileParts]:
    profile = await session.get_one(Profile, version.user_id)
    return profile, await read_parts(session, version.user_id)


async def create(
    session: AsyncSession,
    user_id: uuid.UUID,
    name: str,
    roles: Sequence[str],
    *,
    like: Application | None = None,
) -> CvVersion:
    """A new one, like the CV for an application that they've got ready, or else with what these
    jobs ask for on top. The caller commits."""
    # Two at once could both be the last one there's room for.
    await session.get_one(Profile, user_id, with_for_update=True, populate_existing=True)
    if len(await versions_of(session, user_id)) >= MOST_VERSIONS:
        raise TooManyVersions
    await _is_free(session, user_id, name)
    version = CvVersion(user_id=user_id, name=name, roles=list(roles), changes=[])
    session.add(version)
    if like:
        _keep(version, await _for_the_job(session, like))
    elif roles:
        # Without enough jobs to go by, it starts as their profile.
        with suppress(TooFewJobs):
            await _put_first(session, version)
    await session.flush()
    await session.refresh(version)
    return version


async def rename(
    session: AsyncSession, version: CvVersion, name: str, roles: Sequence[str]
) -> None:
    """What it's called, and what it's for. The caller commits."""
    if name.casefold() != version.name.casefold():
        await _is_free(session, version.user_id, name)
    version.name, version.roles = name, list(roles)
    await _written(session, version)


async def _is_free(session: AsyncSession, user_id: uuid.UUID, name: str) -> None:
    for version in await versions_of(session, user_id):
        if version.name.casefold() == name.casefold():
            raise NameTaken


async def take_over(session: AsyncSession, version: CvVersion, application: Application) -> None:
    """Make it say what the CV for a job says. The caller commits."""
    await _save(session, version, await _for_the_job(session, application))
    row = await session.get(ApplicationCv, application.id, populate_existing=True)
    if row and row.version_id == version.id and row.status != "writing":
        # What was changed for this job alone comes from the version now.
        row.changes = [stored for stored in row.changes if stored["state"] != "accepted"]


async def delete(session: AsyncSession, version: CvVersion) -> None:
    """What went out with it, or was worked on, goes on saying what it says: the changes of the
    version become changes for that job. Every other CV begins from the profile. The caller
    commits."""
    profile, parts = await _profile_of(session, version)
    below = at_home(changes_in(version), profile, parts)
    for row, own in await _on_top_of(session, version):
        every = together(below, own)
        taken = {place_of(change) for change in every}
        others = [change for change in own if change.state != "accepted"]
        for change in carried(others, lines_said(below), {}):
            if place_of(change) not in taken:
                every.append(change)
        await _rewrite(session, row, every, version_id=None)
    await session.delete(version)


async def _for_the_job(session: AsyncSession, application: Application) -> list[Change]:
    """The changes that make the profile into the CV for this job, without what the ad had to do
    with them."""
    row = await session.get(ApplicationCv, application.id)
    job = await session.get_one(Job, application.job_id)
    found = await session.get(JobRequirements, application.job_id)
    below = (await start_of(session, application, row, work_of(job, found))).version
    every = together(
        changes_in(below) if below else [],
        [from_json(stored) for stored in row.changes] if row else [],
    )
    return [replace(change, why=None, ad=(), doubts=(), by_hand=True) for change in every]


def _keep(version: CvVersion, changes: Sequence[Change]) -> None:
    version.changes = [as_json(change) for change in changes]


async def _save(session: AsyncSession, version: CvVersion, changes: Sequence[Change]) -> None:
    """These are its changes from now on. What was changed for a job on top of a line stays with
    that line when it gets other words."""
    old, new = lines_said(changes_in(version)), lines_said(changes)
    _keep(version, changes)
    if old != new:
        for row, own in await _on_top_of(session, version):
            await _rewrite(session, row, carried(own, old, new))
    await _written(session, version)


async def _on_top_of(
    session: AsyncSession, version: CvVersion
) -> list[tuple[ApplicationCv, list[Change]]]:
    """The CVs for a job that begin from it, each with its own changes."""
    rows = await session.scalars(
        select(ApplicationCv).where(ApplicationCv.version_id == version.id).with_for_update()
    )
    return [(row, [from_json(stored) for stored in row.changes]) for row in rows.all()]


async def _rewrite(
    session: AsyncSession, row: ApplicationCv, changes: Sequence[Change], **instead: Any
) -> None:
    """Nobody has touched the CV itself, so it's as old as it was."""
    await session.execute(
        update(ApplicationCv)
        .where(ApplicationCv.application_id == row.application_id)
        .values(
            changes=[as_json(change) for change in changes],
            updated_at=ApplicationCv.updated_at,
            **instead,
        )
    )


async def _written(session: AsyncSession, version: CvVersion) -> None:
    """Write it down, and read the time that the database sets."""
    await session.flush()
    await session.refresh(version, ["updated_at"])


# What the person changes on it. The version has to be locked, and the caller commits.


async def write_by_hand(
    session: AsyncSession, version: CvVersion, kind: TextKind, line: str, text: str
) -> None:
    profile, parts = await _profile_of(session, version)
    now = at_home(changes_in(version), profile, parts)
    await _save(session, version, reworded(profile, parts, now, kind, line, text))


async def list_skills(session: AsyncSession, version: CvVersion, names: Sequence[str]) -> None:
    _, parts = await _profile_of(session, version)
    await _save(session, version, relisted(parts, changes_in(version), names))


async def leave_out(session: AsyncSession, version: CvVersion, entry: str, *, out: bool) -> None:
    profile, parts = await _profile_of(session, version)
    now = at_home(changes_in(version), profile, parts)
    await _save(session, version, taken_off(profile, parts, now, entry, out=out))


async def take_back(session: AsyncSession, version: CvVersion, change_id: str) -> None:
    """The way it is on the profile again."""
    changes = changes_in(version)
    change = next((each for each in changes if each.id == change_id), None)
    if change is None:
        raise NoSuchChange
    await _save(session, version, instead(changes, change, None))


# What a kind of work asks for


async def put_first(session: AsyncSession, version: CvVersion) -> None:
    """Sort it for the jobs it's for."""
    await _put_first(session, version)
    await _written(session, version)


async def _put_first(session: AsyncSession, version: CvVersion) -> None:
    asked = await often_asked(session, version.roles)
    profile, parts = await _profile_of(session, version)
    now = at_home(changes_in(version), profile, parts)
    _keep(version, [*now, *orders_for(asked, profile, parts, now)])


async def often_asked(session: AsyncSession, roles: Sequence[str]) -> Asked:
    """What the open jobs of these kinds ask for, as if they were all one ad. What people added
    themselves doesn't count, because nobody else knows of it."""
    rows = await session.execute(
        select(JobRequirements.must_skills, JobRequirements.nice_skills)
        .join(Job, Job.id == JobRequirements.job_id)
        .where(
            Job.closed_at.is_(None),
            Job.added_by.is_(None),
            of_kinds(roles),
            func.cardinality(JobRequirements.must_skills) > 0,
        )
    )
    ads = rows.all()
    if len(ads) < ENOUGH_JOBS:
        raise TooFewJobs
    asked: defaultdict[str, float] = defaultdict(float)
    for must, nice in ads:
        for slug in {*must, *nice}:
            # A plus counts for half.
            asked[slug] += 1 if slug in must else 0.5
    return _as_one_ad({slug: count / len(ads) for slug, count in asked.items()})


def _as_one_ad(shares: Mapping[str, float]) -> Asked:
    def between(low: float, high: float) -> list[str]:
        return [slug for slug, share in shares.items() if low <= share < high]

    asked = JobRequirements(
        must=[],
        nice=[],
        must_skills=between(OFTEN, 2),
        nice_skills=between(NOW_AND_THEN, OFTEN),
        mentioned_skills=between(AT_TIMES, NOW_AND_THEN),
    )
    return Asked(asked, shares)
