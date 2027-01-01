"""Open applications, to employers that haven't advertised a job."""

import uuid

from fastapi import APIRouter

from landswell.api.applications import detail_of
from landswell.api.problems import LIMIT, NONE, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    ApplicationDetailOut,
    ErrorOut,
    KindOfWorkOut,
    UnaskedIn,
    UnaskedNewIn,
    WorkChoicesOut,
)
from landswell.applications import board, unasked
from landswell.core.auth import CurrentUserDep
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.db import repositories
from landswell.db.models import Job
from landswell.db.usage import DAILY_LIMITS, use_one
from landswell.matching.person import wanted_work
from landswell.profile.store import read_parts
from landswell.reading.roles import ROLES, closeness

router = APIRouter(prefix="/open-applications", tags=["applications"], responses=ERROR_RESPONSES)


@router.get("/kinds")
async def list_kinds_of_work(user: CurrentUserDep, session: SessionDep) -> WorkChoicesOut:
    """What an open application can be about. The kinds that someone looks for come first."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    wants = await repositories.get_preferences(session, user.id)
    wanted = wanted_work(profile, await read_parts(session, user.id), wants)
    return WorkChoicesOut(
        kinds=[
            KindOfWorkOut(value=role, label=ROLES[role])
            for role in sorted(ROLES, key=lambda role: -(closeness(wanted, [role]) or 0))
        ]
    )


@router.post("", status_code=201, responses=LIMIT)
async def begin_unasked(
    body: UnaskedNewIn, user: CurrentUserDep, session: SessionDep
) -> ApplicationDetailOut:
    """Begin an open application, to an employer that hasn't advertised a job. Whoever asks for the
    same again gets the one that's there."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    wish = unasked.Wish(body.company, body.role, body.title, body.location)
    application, is_new = await unasked.begin(session, user.id, wish)
    # It takes the same work as adding a job.
    if is_new and not await use_one(session, user.id, "add_job"):
        await session.rollback()
        raise ApiError(
            429,
            "daily_limit",
            f"You've added {DAILY_LIMITS['add_job']} jobs today. Try again tomorrow.",
        )
    await session.commit()
    return await detail_of(session, user.id, application.id)


@router.put(
    "/{application_id}",
    responses={
        **NONE,
        409: {"model": ErrorOut, "description": "There's another one for this kind of work"},
    },
)
async def change_unasked(
    application_id: uuid.UUID, body: UnaskedIn, user: CurrentUserDep, session: SessionDep
) -> ApplicationDetailOut:
    """Another kind of work, title or place for an open application."""
    with in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
    job = await session.get_one(Job, application.job_id)
    if job.unasked is None or job.added_by != user.id:
        raise ApiError(404, "not_found", "That isn't an open application.")
    try:
        wish = unasked.Wish(job.company_name, body.role, body.title, body.location)
        await unasked.change(session, job, wish)
    except unasked.AlreadyThere as exc:
        raise ApiError(
            409, "there_already", "You have an open application to them for this kind of work."
        ) from exc
    await session.commit()
    return await detail_of(session, user.id, application_id)
