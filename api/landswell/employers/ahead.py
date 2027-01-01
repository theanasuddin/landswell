"""Reading up on an employer before anyone asks: once someone has saved a job there, they may
soon write to them."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import Application, DemoVisitor, Employer, Job, Task
from landswell.demo import DEMO_PERSON
from landswell.employers.names import key_for
from landswell.employers.store import is_fresh
from landswell.tasks.queue import enqueue

READ_EMPLOYER = "read_employer"
# The free models have to last for letters as well.
MOST_A_DAY = 25


async def queue_reading(session: AsyncSession, application: Application) -> bool:
    """Nobody waits for this, so it's only done for employers that we don't know yet, and for so
    many a day. Returns whether it's in the queue."""
    job = await session.get_one(Job, application.job_id)
    key = key_for(job.company_name)
    person = application.user_id
    if DEMO_PERSON in (person, job.added_by) or await session.get(DemoVisitor, person):
        return False
    if is_fresh(await session.get(Employer, key)):
        return False
    since = datetime.now(UTC) - timedelta(days=1)
    queued = select(func.count()).where(Task.kind == READ_EMPLOYER, Task.created_at > since)
    if (await session.scalar(queued) or 0) >= MOST_A_DAY:
        return False
    return bool(
        await enqueue(
            session,
            READ_EMPLOYER,
            {"name": job.company_name, "user_id": str(person)},
            idempotency_key=f"{READ_EMPLOYER}:{key}:{datetime.now(UTC):%Y-%m-%d}",
            # Ads, emails and the daily rounds come first.
            priority=-1,
        )
    )
