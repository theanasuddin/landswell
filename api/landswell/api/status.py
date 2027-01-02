"""Whether everything works, for anyone who asks."""

from datetime import UTC, datetime

from fastapi import APIRouter, Request

from landswell.api.schemas import ServiceOut, StatusDayOut, StatusOut
from landswell.core.config import Settings
from landswell.core.db import SessionDep
from landswell.status.days import standings
from landswell.status.parts import NAMES

router = APIRouter(tags=["health"])


@router.get("/status")
async def status(request: Request, session: SessionDep) -> StatusOut:
    """How each part is doing, and how it did in the last thirty days."""
    settings: Settings = request.app.state.settings
    now = datetime.now(UTC)
    found = await standings(session, settings, now)
    return StatusOut(
        checked_at=now,
        services=[
            ServiceOut(
                key=each.part.key,
                name=NAMES[each.part.key],
                state=each.part.state,
                says=each.part.says,
                worked_at=each.part.worked_at,
                back_at=each.part.back_at,
                since=each.since,
                days=[StatusDayOut(day=day.day, share=day.share) for day in each.days],
            )
            for each in found
        ],
    )
