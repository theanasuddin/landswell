"""Assistants such as Claude and ChatGPT: who's connected, and what someone says to one that wants
to be."""

import uuid

from fastapi import APIRouter

from landswell.api.problems import NONE, Responses
from landswell.api.schemas import (
    ERROR_RESPONSES,
    AssistantAnswerIn,
    AssistantOut,
    AssistantsOut,
    AssistantWishIn,
    AssistantWishOut,
    ErrorOut,
    GoToOut,
)
from landswell.assistants import access
from landswell.assistants.access import Wish
from landswell.assistants.apps import WrongApp, place_of
from landswell.core.auth import CurrentUserDep, not_in_the_demo
from landswell.core.config import SettingsDep
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.db import repositories

router = APIRouter(
    prefix="/assistants",
    tags=["assistants"],
    responses=ERROR_RESPONSES,
    dependencies=[
        not_in_the_demo("The demo has no account of yours to open to Claude or ChatGPT.")
    ],
)
_WRONG: Responses = {422: {"model": ErrorOut, "description": "Nobody should be sent back there"}}


@router.get("")
async def read_assistants(
    user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> AssistantsOut:
    return AssistantsOut(
        address=access.address_of(settings.web_url),
        connected=[
            AssistantOut.model_validate(each) for each in await access.connected(session, user.id)
        ],
    )


@router.delete("/{assistant_id}", status_code=204, responses=NONE)
async def disconnect(assistant_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> None:
    """It can't do anything here from this moment on."""
    if not await access.send_away(session, user.id, assistant_id):
        raise ApiError(404, "not_found", "That one isn't connected any more.")
    await session.commit()


@router.post("/asked", responses=_WRONG)
async def look(
    body: AssistantWishIn, _: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> AssistantWishOut:
    """Who it is that wants in."""
    wish = _wish(body)
    try:
        app = await access.look(session, settings.web_url, wish)
    except WrongApp as exc:
        raise ApiError(422, "wrong_app", str(exc)) from exc
    return AssistantWishOut(name=app.name, place=place_of(wish.return_to), to_change=wish.to_change)


@router.post("/answered", responses=_WRONG)
async def answer(
    body: AssistantAnswerIn, user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> GoToOut:
    """The person's yes or no, and where it takes them."""
    wish, site = _wish(body), settings.web_url
    try:
        if not body.let_in:
            return GoToOut(url=await access.turn_away(session, site, wish))
        await repositories.get_or_create_profile(session, user.id, user.email)
        url = await access.let_in(session, site, user.id, wish, may_change=body.may_change)
    except WrongApp as exc:
        raise ApiError(422, "wrong_app", str(exc)) from exc
    await session.commit()
    return GoToOut(url=url)


def _wish(body: AssistantWishIn) -> Wish:
    return Wish(
        app_id=body.client_id, return_to=body.redirect_uri, challenge=body.code_challenge,
        method=body.code_challenge_method, wants=body.response_type, scope=body.scope,
        state=body.state, resource=body.resource,
    )  # fmt: skip
