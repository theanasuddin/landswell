"""The forms behind ads, and the questions in them."""

import uuid

from fastapi import APIRouter, Request
from sqlalchemy import select

from landswell.api.adding import OutsideDep
from landswell.api.problems import NONE, NOT_NOW, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    FormFieldOut,
    FormOut,
    FormTextIn,
    JobFormOut,
    QuestionsIn,
    TextsOut,
)
from landswell.api.texts import read_texts
from landswell.applications import board
from landswell.core.auth import CurrentUserDep
from landswell.core.db import SessionDep
from landswell.db.models import Application, ApplicationText, Job, Profile
from landswell.forms import store
from landswell.forms.boards import SHARED
from landswell.forms.pasted import form_in
from landswell.forms.shapes import Form
from landswell.forms.sorting import sorted_out
from landswell.letters import store as texts
from landswell.sources.base import make_client
from landswell.sources.text import fold

router = APIRouter(tags=["letters"], responses=ERROR_RESPONSES)


async def _form_out(session: SessionDep, application: Application, form: Form) -> FormOut:
    profile = await session.get_one(Profile, application.user_id)
    there = await session.scalars(
        select(ApplicationText.question).where(
            ApplicationText.application_id == application.id, ApplicationText.kind == "answer"
        )
    )
    known = {fold(question or "") for question in there}
    return FormOut(
        fields=[
            FormFieldOut(
                question=each.field.question,
                part=each.part,
                kind=each.field.kind,
                required=each.field.required,
                max_chars=each.max_chars,
                options=list(each.field.options),
                why=each.why,
                yours=each.yours,
                added=fold(each.field.question) in known,
            )
            for each in sorted_out(form.fields, await store.about(session, profile))
        ],
        cv=form.cv,
        letter=form.letter,
        files=list(form.files),
        by_hand=form.by_hand,
    )


@router.get("/applications/{application_id}/form", responses=NONE)
async def read_form(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, outside: OutsideDep
) -> JobFormOut:
    """What the employer's form asks. Some job boards let programs read their forms, and then it
    can take a few seconds the first time. Otherwise people paste theirs."""
    with in_plain_words():
        application = await board.find(session, user.id, application_id)
    job = await session.get_one(Job, application.job_id)
    if user.in_demo:
        # Its forms are as made up as its ads.
        form = await store.kept(session, job.id)
        return JobFormOut(
            board=None,
            form=await _form_out(session, application, form) if form else None,
            problem=None,
            url=None,
            read_at=None,
        )
    place = await store.place_of(session, job)
    if place is None:
        return JobFormOut(board=None, form=None, problem=None, url=None, read_at=None)
    async with make_client() as client:
        row = await store.read(session, client, outside, job, place)
    form = Form.model_validate(row.form) if row.form else None
    return JobFormOut(
        board=SHARED[place.board.ats],
        form=await _form_out(session, application, form) if form else None,
        problem=row.problem,
        url=place.url,
        read_at=row.read_at,
    )


@router.post("/applications/{application_id}/form", responses=NONE)
async def read_pasted_form(
    application_id: uuid.UUID, body: FormTextIn, user: CurrentUserDep, session: SessionDep
) -> FormOut:
    """The questions in a form that somebody copied. Nothing is kept until they're added."""
    with in_plain_words():
        application = await board.find(session, user.id, application_id)
    return await _form_out(session, application, form_in(body.text))


@router.post("/applications/{application_id}/questions", responses={**NONE, **NOT_NOW})
async def add_questions(
    application_id: uuid.UUID,
    body: QuestionsIn,
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
) -> TextsOut:
    """The questions of a form, all at once. POST the draft of each one, or PUT your own answer."""
    with in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
        asked = [(each.question, each.max_chars) for each in body.questions]
        await texts.add_questions(session, application, asked)
    await session.commit()
    return await read_texts(application_id, user, session, request)
