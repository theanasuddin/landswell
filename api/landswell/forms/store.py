"""The forms behind ads, read when somebody looks at one and kept for the next who does."""

from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.outside import CannotOpen, Outside
from landswell.db.models import Company, Job, JobForm, JobPosting, Profile, ProfileItem
from landswell.forms.boards import SHARED, Place, read_form
from landswell.forms.shapes import Form
from landswell.forms.sorting import Mine
from landswell.jobs.refresh import board_of
from landswell.letters.text import as_people_say
from landswell.sources.base import SourceError
from landswell.sources.urls import parse_job_url
from landswell.typeset.paper import sender_of

# Employers change their forms now and then.
FRESH_FOR = timedelta(days=7)
# After a board didn't answer, or had no form that we can read
TRY_AGAIN = timedelta(hours=3)


async def kept(session: AsyncSession, job_id: int) -> Form | None:
    """What we know of a form without asking anybody."""
    row = await session.get(JobForm, job_id)
    return Form.model_validate(row.form) if row and row.form else None


async def place_of(session: AsyncSession, job: Job) -> Place | None:
    """Where a job's form is, if its board lets programs read it."""
    sightings = await session.execute(
        select(JobPosting, Company)
        .join(Company, Company.id == JobPosting.company_id)
        .where(JobPosting.job_id == job.id, Company.ats.in_(SHARED))
        .order_by(JobPosting.closed_at.desc().nulls_first(), JobPosting.id)
    )
    for posting, company in sightings:
        return Place(board_of(company), posting.external_id, posting.url)
    link = parse_job_url(job.url) or parse_job_url(job.apply_url or "")
    if link and link.board.ats in SHARED:
        return Place(link.board, link.key, job.url)
    return None


async def read(
    session: AsyncSession, client: httpx.AsyncClient, outside: Outside, job: Job, place: Place
) -> JobForm:
    """The form, out of the cupboard while it's fresh. Commits, so that nobody waits for our
    connection while a board takes its time."""
    now = datetime.now(UTC)
    row = await session.get(JobForm, job.id)
    if row and (job.closed_at or now - row.read_at < (FRESH_FOR if row.form else TRY_AGAIN)):
        return row
    job_id = job.id
    await session.commit()
    form: Form | None = None
    problem: str | None = None
    try:
        form = await read_form(client, outside, place)
    except (SourceError, CannotOpen) as exc:
        problem = str(exc)
    values = {
        "form": form.model_dump(mode="json") if form else None,
        "problem": None if form else problem or "There's no form that we can read.",
        "read_at": now,
    }
    if not form and row and row.form:
        # An older one is better than none.
        values = {"read_at": now - FRESH_FOR + TRY_AGAIN}
    upsert = insert(JobForm).values(job_id=job_id, **values)
    await session.execute(
        upsert.on_conflict_do_update(index_elements=["job_id"], set_=values).execution_options(
            synchronize_session=False
        )
    )
    await session.commit()
    return await session.get_one(JobForm, job_id, populate_existing=True)


async def about(session: AsyncSession, profile: Profile) -> Mine:
    """What forms want to know that's on a profile."""
    sender = sender_of(profile)
    last = await session.scalar(
        select(ProfileItem)
        .where(ProfileItem.user_id == profile.user_id, ProfileItem.kind == "experience")
        .order_by(ProfileItem.is_current.desc(), ProfileItem.position)
        .limit(1)
    )
    return Mine(
        name=sender.name or None,
        email=sender.email or None,
        phone=sender.phone or None,
        place=sender.place or None,
        links=sender.links,
        employer=as_people_say(last.organization) if last and last.organization else None,
        role=last.title if last else None,
    )
