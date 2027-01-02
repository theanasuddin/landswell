"""Which ads someone can see, which ones a model can, and how to get at their words."""

import uuid

from sqlalchemy import ColumnElement, and_, inspect, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import THE_AD, DemoVisitor, Job
from landswell.demo import DEMO_PERSON


def listed_for(user_id: uuid.UUID) -> ColumnElement[bool]:
    """What someone's lists of jobs, and the numbers about them, are made of: the ads from the
    job boards, and those they added themselves. The ones that were written for the demo aren't
    among them, because whoever looks for a job there should find real ones. Neither is an open
    application, which nobody has advertised."""
    from_boards = Job.added_by.is_(None)
    their_own = and_(Job.added_by == user_id, Job.unasked.is_(None))
    return from_boards if user_id == DEMO_PERSON else or_(from_boards, their_own)


def visible_to(user_id: uuid.UUID) -> ColumnElement[bool]:
    """The ads someone can open. For visitors of the demo that's also the ones on its board."""
    in_the_demo = select(DemoVisitor.user_id).where(DemoVisitor.user_id == user_id).exists()
    return or_(
        Job.added_by.is_(None),
        Job.added_by == user_id,
        and_(Job.added_by == DEMO_PERSON, in_the_demo),
    )


async def with_the_ad(session: AsyncSession, job_id: int) -> Job:
    """A job with the words of its ad, which most queries leave out."""
    job = await session.get_one(Job, job_id, options=THE_AD)
    # The session may have had it from one of those.
    missing = {"description_html", "description_text"} & inspect(job).unloaded
    if missing:
        await session.refresh(job, missing)
    return job


def for_models() -> ColumnElement[bool]:
    """Ads that a model may read by itself. What visitors of the demo add isn't among them."""
    return or_(Job.added_by.is_(None), Job.added_by.not_in(select(DemoVisitor.user_id)))
