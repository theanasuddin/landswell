"""Open applications, which go to an employer that hasn't advertised anything.

Many jobs never turn up on a board, and people write to employers on their own. There's no ad to
go by then. So the job that stands on the board is made here, and only the person sees it: who
they write to, and the kind of work they'd like to do there. What jobs of this kind ask for decides
which of their work comes first on the CV and in the letter. That's a guess about this employer, so
no text may say that they work with it.
"""

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any, Literal

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.applications import board
from landswell.cv.versions import ENOUGH_JOBS, NOW_AND_THEN, OFTEN
from landswell.db.models import Application, Job, JobRequirements
from landswell.employers.names import key_for, names_with
from landswell.jobs.reading import read_ads
from landswell.jobs.search import of_kinds
from landswell.reading.skills import LINES_OF_WORK
from landswell.sources.locations import place

# What someone would like to work in, in a sentence or as the title of a letter.
WORK: Mapping[str, str] = {
    "software": "software development",
    "backend": "backend development",
    "frontend": "frontend development",
    "fullstack": "full-stack development",
    "mobile": "mobile development",
    "games": "game development",
    "embedded": "embedded software",
    "data_engineering": "data engineering",
    "data_science": "data science",
    "analytics": "data analytics",
    "ml": "AI and machine learning",
    "research": "research",
    "architecture": "software architecture",
    "cloud": "cloud and DevOps",
    "security": "security",
    "testing": "software testing",
    "it": "IT support",
    "solutions": "technical consulting",
    "tech_lead": "engineering management",
    "hardware": "hardware design",
    "engineering": "engineering",
    "product": "product management",
    "project": "project management",
    "design": "design",
    "sales": "sales",
    "marketing": "marketing",
    "customers": "customer service",
    "operations": "operations",
    "people": "recruiting and HR",
    "finance": "finance",
    "legal": "legal work",
}
# A letter and a CV have no use for more than that.
MOST_MUST, MOST_NICE = 8, 8
# The share of an employer's own ads that have to name a skill.
HALF = 0.5


class AlreadyThere(Exception):
    """They have one for this employer and this kind of work."""


@dataclass(frozen=True)
class Wish:
    """What someone would like to do, and where."""

    company: str
    role: str
    # "Data engineer or analyst", when the kind of work says too little.
    title: str | None = None
    location: str | None = None

    @property
    def called(self) -> str:
        work = WORK[self.role]
        return self.title or work[0].upper() + work[1:]


@dataclass(frozen=True)
class LookedFor:
    """What jobs of a kind ask for, the usual things first."""

    must: tuple[str, ...] = ()
    nice: tuple[str, ...] = ()
    # Whose ads say so: this employer's own ones, or the open jobs of everyone.
    by: Literal["them", "others"] | None = None
    ads: int = 0


async def begin(session: AsyncSession, user_id: uuid.UUID, wish: Wish) -> tuple[Application, bool]:
    """Put it on the person's board. Whoever asks for the same again gets the one that's there.
    Returns whether it's new as well. The caller commits."""
    values = await _as_a_job(session, user_id, wish)
    job_id = await session.scalar(
        insert(Job)
        .values(added_by=user_id, fingerprint=_mark_of(user_id, wish), **values)
        .on_conflict_do_nothing(index_elements=["fingerprint"])
        .returning(Job.id)
    )
    if job_id is None:
        mark = _mark_of(user_id, wish)
        there = (await session.scalars(select(Job.id).where(Job.fingerprint == mark))).one()
        return await board.keep(session, user_id, there), False
    await read_ads(session, job_ids=[job_id])
    return await board.keep(session, user_id, job_id), True


async def change(session: AsyncSession, job: Job, wish: Wish) -> None:
    """Another kind of work, or another name for it. The employer stays. The caller commits."""
    assert job.added_by is not None
    wish = Wish(job.company_name, wish.role, wish.title, wish.location)
    mark = _mark_of(job.added_by, wish)
    if await session.scalar(select(Job.id).where(Job.fingerprint == mark, Job.id != job.id)):
        raise AlreadyThere
    values = await _as_a_job(session, job.added_by, wish)
    for name, value in {**values, "fingerprint": mark, "reader_version": 0}.items():
        setattr(job, name, value)
    await session.flush()
    await read_ads(session, job_ids=[job.id])


def _mark_of(user_id: uuid.UUID, wish: Wish) -> str:
    return f"open:{user_id}:{key_for(wish.company)}:{wish.role}"


async def _as_a_job(session: AsyncSession, user_id: uuid.UUID, wish: Wish) -> dict[str, Any]:
    where = place([wish.location] if wish.location else [], [])
    found = await looked_for(session, user_id, wish.company, wish.role)
    return {
        "title": wish.called,
        "company_name": wish.company,
        "location_text": wish.location,
        "countries": where.countries,
        "cities": where.cities,
        "location_scope": where.scope(remote=False),
        "language": "en",
        "url": "",
        "canonical_url": "",
        "unasked": {"role": wish.role, **asdict(found)},
    }


async def looked_for(
    session: AsyncSession, user_id: uuid.UUID, company: str, role: str
) -> LookedFor:
    """Their own ads for this kind of work say most, closed ones included. Without any, it's what
    all open jobs of this kind ask for."""
    names = await names_with(session, user_id, key_for(company))
    theirs = await _asked_in(session, role, Job.company_name.in_(names))
    if theirs:
        return _sorted_out(theirs, "them", often=HALF, at_times=0)
    everyones = await _asked_in(session, role, Job.closed_at.is_(None))
    if len(everyones) < ENOUGH_JOBS:
        return LookedFor()
    return _sorted_out(everyones, "others", often=OFTEN, at_times=NOW_AND_THEN)


type _Ads = Sequence[tuple[Sequence[str], Sequence[str]]]


async def _asked_in(session: AsyncSession, role: str, which: ColumnElement[bool]) -> _Ads:
    """The skills that ads on the job boards must have, and those that are a plus."""
    rows = await session.execute(
        select(JobRequirements.must_skills, JobRequirements.nice_skills)
        .join(Job, Job.id == JobRequirements.job_id)
        .where(
            which,
            Job.added_by.is_(None),
            of_kinds([role]),
            func.cardinality(JobRequirements.must_skills) > 0,
        )
    )
    return [(must, nice) for must, nice in rows]


def _sorted_out(
    ads: _Ads, by: Literal["them", "others"], *, often: float, at_times: float
) -> LookedFor:
    shares: defaultdict[str, float] = defaultdict(float)
    for must, nice in ads:
        for slug in {*must, *nice} - LINES_OF_WORK:
            # A plus counts for half.
            shares[slug] += (1 if slug in must else 0.5) / len(ads)
    usual_first = sorted(shares, key=lambda slug: (-shares[slug], slug))
    must = [slug for slug in usual_first if shares[slug] >= often][:MOST_MUST]
    nice = [slug for slug in usual_first if slug not in must and shares[slug] >= at_times]
    return LookedFor(tuple(must), tuple(nice[:MOST_NICE]), by, len(ads))
