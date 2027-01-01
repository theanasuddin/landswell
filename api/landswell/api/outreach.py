"""Emails to employers and the people they go to. Nothing is sent from here: the person does that in
their own mail program, and tells us."""

import uuid
from collections.abc import Mapping
from datetime import datetime

from fastapi import APIRouter

from landswell.api.employers import Employer
from landswell.api.problems import NONE, NOT_NOW, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    ContactIn,
    ContactOut,
    ContactsOut,
    EmailHeadIn,
    EmailIn,
    EmailOfferOut,
    PersonIn,
    PersonOut,
    TextOut,
)
from landswell.api.texts import after_a_change
from landswell.applications import board
from landswell.core.auth import CurrentUserDep
from landswell.core.db import SessionDep
from landswell.db import repositories
from landswell.letters import store as texts
from landswell.letters.sources import read_both_sides
from landswell.outreach import people, store
from landswell.outreach.people import Person
from landswell.outreach.plain import Recipient
from landswell.outreach.purposes import FOR_A_MODEL

router = APIRouter(tags=["emails to employers"], responses=ERROR_RESPONSES)


def _recipient(given: ContactIn | None) -> Recipient | None:
    if given is None or not (given.name or given.email):
        return None
    return Recipient(given.name, given.role, given.email, given.phone)


def _contact(person: Person | None) -> ContactOut | None:
    return ContactOut.model_validate(person) if person else None


def _person(person: Person, wrote: Mapping[str, datetime]) -> PersonOut:
    return PersonOut(
        id=person.id, name=person.name, role=person.role, email=person.email, phone=person.phone,
        note=person.note, source=person.source, is_in_the_ad=person.is_in_the_ad,
        takes_applications=person.takes_applications,
        wrote_at=wrote.get(person.email.lower()) if person.email else None,
    )  # fmt: skip


# For one application


@router.get("/applications/{application_id}/contacts", responses=NONE)
async def read_contacts(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> ContactsOut:
    """Who there is to write to, and which emails make sense now."""
    with in_plain_words():
        application = await board.find(session, user.id, application_id)
    sides = await read_both_sides(session, application)
    found = await store.contacts_for(session, application, sides)
    wrote = await people.wrote_on(session, user.id)
    return ContactsOut(
        people=[_person(each, wrote) for each in found.people],
        offers=[
            EmailOfferOut(
                purpose=each.purpose,
                why=each.why,
                for_a_model=each.purpose in FOR_A_MODEL,
                to=_contact(each.to),
            )
            for each in found.offers
        ],
        questions=list(found.questions),
    )


@router.post("/applications/{application_id}/emails", responses={**NONE, **NOT_NOW})
async def begin_email(
    application_id: uuid.UUID, body: EmailIn, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    """An email in plain words, which is there at once. POST its draft to have a model make more of
    it."""
    with in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
        sides = await read_both_sides(session, application)
        text = await store.begin(
            session, application, sides, body.purpose,
            to=_recipient(body.to), said=body.said, agrees=body.agrees,
        )  # fmt: skip
    return await after_a_change(session, text, application)


@router.put("/texts/{text_id}/email", responses={**NONE, **NOT_NOW})
async def address_email(
    text_id: uuid.UUID, body: EmailHeadIn, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    """Who it goes to, and its subject. The greeting changes with the person."""
    with in_plain_words():
        text, application = await texts.find(session, user.id, text_id, to_change=True)
        if text.kind != "email":
            raise texts.NoSuchText
    sides = await read_both_sides(session, application)
    store.address(text, sides, _recipient(body.to), body.subject)
    return await after_a_change(session, text, application)


@router.post("/texts/{text_id}/sent", responses={**NONE, **NOT_NOW})
async def email_is_sent(text_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> TextOut:
    """Say that it's on its way. The application moves along with it, and there's a day to look
    for an answer."""
    with in_plain_words():
        text, application = await _to_send(session, user.id, text_id)
        if texts.look_over(text, await read_both_sides(session, application)).in_doubt:
            raise texts.InDoubt
        today = await board.today_for(session, user.id)
        await store.mark_sent(session, application, text, today=today)
    return await after_a_change(session, text, application)


@router.delete("/texts/{text_id}/sent", responses={**NONE, **NOT_NOW})
async def email_is_not_sent(
    text_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    """It hasn't gone out after all. What came with it goes too."""
    with in_plain_words():
        text, application = await _to_send(session, user.id, text_id)
        today = await board.today_for(session, user.id)
        await store.mark_unsent(session, application, text, today=today)
    return await after_a_change(session, text, application)


async def _to_send(session: SessionDep, user_id: uuid.UUID, text_id: uuid.UUID):
    text, there = await texts.find(session, user_id, text_id, to_change=True, sent_too=True)
    if text.kind != "email":
        raise texts.NoSuchText
    return text, await board.find(session, user_id, there.id, to_change=True)


# The people at an employer


def _as_person(body: PersonIn) -> Person:
    return Person("own", body.name, body.role, body.email, body.phone, body.note)


async def _at(session: SessionDep, employer: Employer) -> list[PersonOut]:
    wrote = await people.wrote_on(session, employer.user_id)
    known = await people.written_down(session, employer.user_id, employer.key)
    return [_person(each, wrote) for each in known]


@router.get("/employers/{key}/people", responses=NONE)
async def list_people(employer: Employer, session: SessionDep) -> list[PersonOut]:
    """Those that the person has written down or written to."""
    return await _at(session, employer)


@router.post("/employers/{key}/people", responses={**NONE, **NOT_NOW})
async def add_person(
    body: PersonIn, employer: Employer, user: CurrentUserDep, session: SessionDep
) -> list[PersonOut]:
    await repositories.get_or_create_profile(session, user.id, user.email)
    with in_plain_words():
        await people.add(session, user.id, employer.key, _as_person(body))
    await session.commit()
    return await _at(session, employer)


@router.put("/employers/{key}/people/{person_id}", responses=NONE)
async def change_person(
    person_id: uuid.UUID, body: PersonIn, employer: Employer, session: SessionDep
) -> list[PersonOut]:
    with in_plain_words():
        await people.change(session, employer.user_id, person_id, _as_person(body))
    await session.commit()
    return await _at(session, employer)


@router.delete("/employers/{key}/people/{person_id}", responses=NONE)
async def forget_person(
    person_id: uuid.UUID, employer: Employer, session: SessionDep
) -> list[PersonOut]:
    with in_plain_words():
        await people.forget(session, employer.user_id, person_id)
    await session.commit()
    return await _at(session, employer)
