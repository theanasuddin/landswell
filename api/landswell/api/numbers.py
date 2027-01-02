"""What the public pages tell about the job boards. Anyone may ask."""

from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy import func, select

from landswell.api.schemas import (
    AskedForInFinlandOut,
    AskedForOut,
    FinnishSplitOut,
    NumbersOut,
    UsualPayOut,
    WantedOut,
)
from landswell.core.db import SessionDep
from landswell.db.models import Job
from landswell.insights.asked import Asked, what_jobs_ask_for

router = APIRouter(tags=["numbers"])


@router.get("/numbers")
async def numbers(session: SessionDep) -> NumbersOut:
    """How many jobs are open right now, and how many employers have one."""
    from_boards = select(func.count(), func.count(Job.company_name.distinct())).where(
        Job.closed_at.is_(None), Job.added_by.is_(None)
    )
    open_jobs, employers = (await session.execute(from_boards)).one()
    return NumbersOut(open_jobs=open_jobs, employers=employers)


@router.get("/numbers/skills")
async def skills(session: SessionDep) -> AskedForInFinlandOut:
    """What the open tech jobs in Finland ask for. The page that shows it asks once an hour."""
    found = await what_jobs_ask_for(session)
    return AskedForInFinlandOut(
        counted_at=datetime.now(UTC),
        all=_out(found.all),
        kinds=[_out(kind) for kind in found.kinds],
    )


def _out(asked: Asked) -> AskedForOut:
    return AskedForOut(
        key=asked.key,
        name=asked.name,
        jobs=asked.jobs,
        employers=asked.employers,
        skills=[WantedOut(slug=each.slug, name=each.name, jobs=each.jobs) for each in asked.skills],
        finnish=FinnishSplitOut(
            needed=asked.finnish["needed"],
            plus=asked.finnish["plus"],
            not_asked=asked.finnish["not_asked"],
        ),
        years=asked.years,
        with_years=asked.with_years,
        pay=asked.pay and UsualPayOut(low=asked.pay.low, high=asked.pay.high, jobs=asked.pay.jobs),
    )
