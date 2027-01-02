"""CVs: what to change on one for a job, what people notice, and the finished thing on paper."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.sse import EventSourceResponse
from sqlalchemy import select

from landswell.api.files import A_FILE, FileFormat, file_of, set_in_type
from landswell.api.problems import LIMIT, NONE, NOT_NOW, in_plain_words
from landswell.api.profile import full_profile
from landswell.api.schemas import (
    ERROR_RESPONSES,
    CvChangeOut,
    CvDecisionIn,
    CvDocumentOut,
    CvEntriesIn,
    CvEntryIn,
    CvLengthOut,
    CvOut,
    CvSkillsIn,
    CvStartIn,
    CvStartOut,
    CvVersionNameOut,
    CvWordingIn,
    DiffPartOut,
    FullProfileOut,
    NoticeLeftIn,
    NoticeOut,
    NoticesOut,
    RecordedLookOut,
    SourceLineOut,
    TypoIn,
    WritingStepOut,
)
from landswell.applications import board
from landswell.core.auth import CurrentUser, CurrentUserDep
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.core.live import Live
from landswell.cv import store
from landswell.cv.changes import TEXTS, Change, diff
from landswell.cv.document import language_written
from landswell.cv.entries import put_on_cv
from landswell.cv.noticed import notices
from landswell.cv.starts import Start
from landswell.cv.typos import correct
from landswell.db import repositories
from landswell.db.models import Application, Preferences
from landswell.db.usage import DAILY_LIMITS, left_today
from landswell.demo import tailoring as recording
from landswell.profile.store import read_parts
from landswell.typeset.store import cv_for, own_cv, read_choices

router = APIRouter(tags=["cvs"], responses=ERROR_RESPONSES)

# Of the things someone wants to leave the way they are, the last ones they said so about.
MOST_LEFT = 200


def change_out(change: Change) -> CvChangeOut:
    return CvChangeOut(
        id=change.id,
        kind=change.kind,
        state=change.state,
        before=list(change.before),
        after=list(change.after),
        diff=[DiffPartOut.model_validate(part) for part in diff(change.was, change.text)]
        if change.kind in TEXTS
        else [],
        why=change.why,
        ad=[SourceLineOut(text=line.text, where=line.where) for line in change.ad],
        doubts=list(change.doubts),
        by_hand=change.by_hand,
    )


def _start(start: Start) -> CvStartOut:
    return CvStartOut(
        version=start.version.id if start.version else None,
        fitting=start.fitting.id if start.fitting else None,
        versions=[CvVersionNameOut.model_validate(each) for each in start.versions],
        roles=list(start.work),
    )


async def _out(
    session: SessionDep, user: CurrentUser, application: Application, found: store.Look
) -> CvOut:
    row = found.row
    shown = await recording.on_show(session, user.id) if user.in_demo else None
    return CvOut(
        status=row.status if row else "none",  # type: ignore[arg-type]
        start=_start(found.start),
        cv=CvDocumentOut.model_validate(found.marked),
        changes=[change_out(change) for change in found.changes],
        open=found.count("open"),
        accepted=found.count("accepted"),
        skills_left_out=found.skills_left_out,
        gaps=[list(gap) for gap in found.gaps],
        can_write=found.can_write,
        new_wordings=found.new_wordings,
        steps=[WritingStepOut(**step) for step in row.steps] if row else [],
        made_by=row.made_by if row else None,
        problem=row.problem if row else None,  # type: ignore[arg-type]
        retry_at=row.retry_at if row else None,
        left=await left_today(session, application.user_id, "suggest_cv"),
        a_day=DAILY_LIMITS["suggest_cv"],
        updated_at=row.updated_at if row else None,
        recorded=RecordedLookOut(application_id=shown.id, company=recording.FOR) if shown else None,
    )


async def _mine(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> Application:
    with in_plain_words():
        return await board.find(session, user.id, application_id)


async def _mine_to_change(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> Application:
    with in_plain_words():
        return await board.find(session, user.id, application_id, to_change=True)


type Mine = Annotated[Application, Depends(_mine)]
type MineToChange = Annotated[Application, Depends(_mine_to_change)]


@router.get("/applications/{application_id}/cv", responses=NONE)
async def read_cv(application: Mine, user: CurrentUserDep, session: SessionDep) -> CvOut:
    """The CV for one job, with every change in its place."""
    return await _out(session, user, application, await store.look(session, application))


_ONLY_RECORDED = (
    "The demo asks no models. You can change any line of this CV yourself, and watch how a model "
    f"went through the one for {recording.FOR}."
)


async def _begun(
    application: MineToChange, user: CurrentUserDep, session: SessionDep, request: Request
) -> AsyncIterator[Live]:
    application_id = application.id
    sessions = request.app.state.sessionmaker
    if user.in_demo:
        shown = await recording.on_show(session, user.id)
        if shown is None or shown.id != application_id:
            raise ApiError(403, "demo", _ONLY_RECORDED)
        with in_plain_words():
            await store.begin(session, application, counts_as="watch_letter")
        reading = store.read_by(recording.play, sessions, application_id, counts_as="watch_letter")
    else:
        with in_plain_words():
            await store.begin(session, application)
        reading = store.write(sessions, request.app.state.settings, application_id)
    async with reading as live:
        yield live


@router.post(
    "/applications/{application_id}/cv",
    response_class=EventSourceResponse,
    responses={**NONE, **NOT_NOW, **LIMIT},
)
async def suggest_changes(
    live: Annotated[Live, Depends(_begun)], user: CurrentUserDep, request: Request
) -> AsyncIterator[CvOut]:
    """Look for what to change. The answer is a stream: the whole CV again after every step.
    What the person accepted or skipped before stays.

    Closing the stream doesn't stop it. GET the CV to see how it went. In the demo it's a
    recording, for the application that the CV names under `recorded`.
    """
    async for _ in live.changes():
        async with request.app.state.sessionmaker() as session:
            if application := await session.get(Application, live.id):
                yield await _out(session, user, application, await store.look(session, application))


@router.put("/applications/{application_id}/cv/changes/{change_id}", responses={**NONE, **NOT_NOW})
async def decide_on_change(
    change_id: str,
    body: CvDecisionIn,
    application: MineToChange,
    user: CurrentUserDep,
    session: SessionDep,
) -> CvOut:
    """Accept a change, skip it, or open it again."""
    with in_plain_words():
        found = await store.decide(session, application, change_id, body.state)
    return await _out(session, user, application, found)


@router.post("/applications/{application_id}/cv/accept", responses={**NONE, **NOT_NOW})
async def accept_all_changes(
    application: MineToChange, user: CurrentUserDep, session: SessionDep
) -> CvOut:
    """Accept what's still open, but for those with something that only the person can tell."""
    with in_plain_words():
        found = await store.accept_all(session, application)
    return await _out(session, user, application, found)


@router.put("/applications/{application_id}/cv/wording", responses={**NONE, **NOT_NOW})
async def write_by_hand(
    body: CvWordingIn, application: MineToChange, user: CurrentUserDep, session: SessionDep
) -> CvOut:
    """A headline, a summary or a line in the person's own words, or a line less."""
    with in_plain_words():
        found = await store.write_by_hand(session, application, body.kind, body.line, body.text)
    return await _out(session, user, application, found)


@router.put("/applications/{application_id}/cv/skills", responses={**NONE, **NOT_NOW})
async def list_skills(
    body: CvSkillsIn, application: MineToChange, user: CurrentUserDep, session: SessionDep
) -> CvOut:
    """Which skills it names, in their order."""
    with in_plain_words():
        found = await store.list_skills(session, application, body.names)
    return await _out(session, user, application, found)


@router.put("/applications/{application_id}/cv/start", responses={**NONE, **NOT_NOW})
async def begin_from(
    body: CvStartIn, application: MineToChange, user: CurrentUserDep, session: SessionDep
) -> CvOut:
    """Begin from a version of their CV, or from their profile. What was changed for this job
    stays on top of it."""
    with in_plain_words():
        found = await store.begin_from(session, application, body.version)
    return await _out(session, user, application, found)


@router.put("/applications/{application_id}/cv/entries/{key}", responses={**NONE, **NOT_NOW})
async def leave_out_entry(
    key: str,
    body: CvEntryIn,
    application: MineToChange,
    user: CurrentUserDep,
    session: SessionDep,
) -> CvOut:
    """Do without a job, a project or a degree on this CV, or put it back."""
    with in_plain_words():
        found = await store.leave_out(session, application, key, out=body.left_out)
    return await _out(session, user, application, found)


@router.delete("/applications/{application_id}/cv", responses={**NONE, **NOT_NOW})
async def start_over(application: MineToChange, user: CurrentUserDep, session: SessionDep) -> CvOut:
    """Forget every change."""
    with in_plain_words():
        found = await store.start_over(session, application)
    return await _out(session, user, application, found)


# Their CV for no job in particular


@router.put("/profile/cv/entries", responses=NONE)
async def keep_off_cv(
    body: CvEntriesIn, user: CurrentUserDep, session: SessionDep
) -> FullProfileOut:
    """Keep jobs, projects or sections of their own off every CV, or put them on it again. They
    stay on the profile."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    if not await put_on_cv(session, user.id, body.keys, on=not body.left_out):
        raise ApiError(404, "not_found", "That isn't on your profile any more.")
    await session.commit()
    return await full_profile(session, user)


# What people notice


@router.get("/profile/cv/noticed")
async def read_notices(user: CurrentUserDep, session: SessionDep) -> NoticesOut:
    """What people would miss in their CV, or stumble over. An empty profile has none yet."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    parts = await read_parts(session, user.id)
    if not parts.items and not parts.skills:
        return NoticesOut(notices=[])
    design = (await read_choices(session, user.id)).design(language_written(profile, parts))
    found = notices(profile, parts, design, await board.today_for(session, user.id))
    left = (await repositories.get_preferences(session, user.id)).cv_left_as_is
    return NoticesOut(
        notices=[NoticeOut(**asdict(notice), left=notice.key in left) for notice in found]
    )


@router.put("/profile/cv/noticed", status_code=204)
async def leave_notice(body: NoticeLeftIn, user: CurrentUserDep, session: SessionDep) -> None:
    """Say that something is fine the way it is, or that it isn't after all."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    theirs = Preferences.user_id == user.id
    left = await session.scalar(select(Preferences.cv_left_as_is).where(theirs).with_for_update())
    keys = [key for key in left or [] if key != body.key]
    if body.left:
        keys = [*keys, body.key][-MOST_LEFT:]
    await repositories.save_quietly(session, theirs, {"cv_left_as_is": keys})


@router.post("/profile/cv/noticed/correct", responses=NONE)
async def correct_typo(body: TypoIn, user: CurrentUserDep, session: SessionDep) -> FullProfileOut:
    """Put a typo right, everywhere it stands on the profile."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    parts = await read_parts(session, user.id)
    if not await correct(session, profile, parts, body.word, body.meant):
        raise ApiError(404, "not_found", "That word isn't on your profile any more.")
    await session.commit()
    return await full_profile(session, user)


# On paper


@router.get("/applications/{application_id}/cv/length", responses={**NONE, **LIMIT})
async def measure_cv(application: Mine, session: SessionDep) -> CvLengthOut:
    """How many pages the PDF takes. Only LaTeX can tell, so it's set in type to find out."""
    paper = await cv_for(session, application)
    design = (await read_choices(session, application.user_id)).design(paper.written)
    fitted = await set_in_type(session, application.user_id, paper, design)
    return CvLengthOut(pages=fitted.printed.pages, at_most=design.pages)


@router.get(
    "/applications/{application_id}/cv/{format}",
    response_class=Response,
    responses={**NONE, **LIMIT, **A_FILE},
)
async def cv_as_file(format: FileFormat, application: Mine, session: SessionDep) -> Response:
    """The CV for one job, with the changes that were accepted."""
    paper = await cv_for(session, application)
    return await file_of(session, application.user_id, paper, format)


@router.get("/profile/cv/{format}", response_class=Response, responses={**LIMIT, **A_FILE})
async def profile_as_file(
    format: FileFormat, user: CurrentUserDep, session: SessionDep
) -> Response:
    """The whole profile as a CV, for no job in particular."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    return await file_of(session, user.id, await own_cv(session, profile), format)
