"""The second step at sign-in. Supabase does most of it with the browser directly: see
landswell.account.second_step."""

from fastapi import APIRouter, Request

from landswell.account import second_step
from landswell.api.schemas import ErrorOut, SecondStepOut, SpareCodeIn, SpareCodeOut
from landswell.core.auth import CurrentUserDep, SomeoneDep, not_in_the_demo
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.core.limits import Limiter, too_much
from landswell.db import repositories
from landswell.db.models import SecondStep

router = APIRouter(prefix="/me/second-step", tags=["me"])

_NO_ACCOUNT = not_in_the_demo("The demo has no sign-in, so there's nothing to protect.")
# Nobody guesses it, and this keeps them from trying.
_tries = Limiter(8, 3600)


@router.get("")
async def read_second_step(user: CurrentUserDep, session: SessionDep) -> SecondStepOut:
    """When they got their spare code. Whether they have a phone here, Supabase knows."""
    row = await session.get(SecondStep, user.id)
    return SecondStepOut(spare_made_at=row.spare_made_at if row else None)


@router.post(
    "/spare",
    dependencies=[_NO_ACCOUNT],
    responses={409: {"model": ErrorOut, "description": "The second step isn't on"}},
)
async def make_spare_code(user: CurrentUserDep, session: SessionDep) -> SpareCodeOut:
    """A new spare code, shown this once. The old one stops working."""
    if not user.both_steps:
        raise ApiError(409, "one_step", "Turn on the second step first.")
    await repositories.get_or_create_profile(session, user.id, user.email)
    code = await second_step.new_spare_code(session, user.id)
    await session.commit()
    return SpareCodeOut(code=code)


@router.post(
    "/lost",
    status_code=204,
    responses={422: {"model": ErrorOut, "description": "It isn't their code"}},
)
async def use_spare_code(
    body: SpareCodeIn, request: Request, user: SomeoneDep, session: SessionDep
) -> None:
    """Get in without the phone. Turns the second step off, and signs them out everywhere else."""
    if user.in_demo:
        raise ApiError(403, "demo", "The demo has no sign-in, so there's nothing to get into.")
    if wait := _tries.wait_for(str(user.id)):
        raise too_much(wait)
    try:
        await second_step.turn_off_with_spare_code(
            session, request.app.state.settings, user.id, body.code, user.session_id
        )
    except second_step.WrongCode as exc:
        raise ApiError(
            422,
            "wrong_code",
            "That isn't your spare code. Check each letter, or use the last one you made.",
            field="code",
        ) from exc
    await session.commit()
    request.app.state.standings.forget(user)
