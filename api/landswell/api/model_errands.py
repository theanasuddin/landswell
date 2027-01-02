"""What the page that's open on someone's computer does for a model there: it comes for questions,
and it brings the answers. `landswell.llm.errands` has the rest."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncEngine

from landswell.api.schemas import ERROR_RESPONSES, ErrandAnswerIn, ErrandOut, ErrandsOut
from landswell.core.auth import CurrentUserDep, not_in_the_demo
from landswell.core.config import Settings
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.llm import errands
from landswell.llm.errands import LOOK, Brought

router = APIRouter(
    prefix="/models/errands",
    tags=["models"],
    responses=ERROR_RESPONSES,
    dependencies=[not_in_the_demo("The demo doesn't ask any models.")],
)


def _settings(request: Request) -> Settings:
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(_settings)]


@router.get("")
async def look_for_errands(
    request: Request,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
    at: Annotated[list[str], Query(max_length=10)],
    working: Annotated[list[uuid.UUID], Query(max_length=20)] = [],  # noqa: B006
    wait: Annotated[float, Query(ge=0, le=LOOK)] = LOOK,
) -> ErrandsOut:
    """The questions for programs that this page can reach. Waits for the first one. `working`
    are those that it hasn't got an answer to yet."""
    engine = session.bind
    assert isinstance(engine, AsyncEngine)
    await session.commit()
    found = await errands.look_for_work(
        engine,
        settings,
        user.id,
        at,
        working=working,
        seconds=wait,
        is_gone=request.is_disconnected,
    )
    return ErrandsOut(errands=[ErrandOut.model_validate(each) for each in found])


@router.put("/{errand_id}", status_code=204)
async def bring_answer(
    errand_id: uuid.UUID,
    body: ErrandAnswerIn,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
) -> None:
    """What the program said, or what kept the page from asking it. Nothing happens when nobody
    waits for it any more."""
    if body.hindered is None and body.status is None:
        raise ApiError(422, "nothing_said", "Say what came back.")
    kept = {"retry-after": body.retry_after} if body.retry_after else {}
    answer = body.hindered or Brought(body.status or 0, kept, body.content)
    await errands.bring(session, settings, user.id, errand_id, answer)
