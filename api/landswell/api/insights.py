"""The numbers behind the Insights page."""

from fastapi import APIRouter

from landswell.api.schemas import (
    ERROR_RESPONSES,
    InsightsOut,
    MarketOut,
    ProgressOut,
    TrendsOut,
)
from landswell.core.auth import CurrentUserDep
from landswell.core.db import SessionDep
from landswell.insights.market import read_market
from landswell.insights.months import read_trends
from landswell.insights.progress import read_progress
from landswell.jobs.search import read_viewer

router = APIRouter(tags=["insights"], responses=ERROR_RESPONSES)


@router.get("/insights")
async def read_insights(user: CurrentUserDep, session: SessionDep) -> InsightsOut:
    """What the jobs within reach ask for, and how far the person's own applications got."""
    viewer = await read_viewer(session, user.id)
    market = await read_market(session, viewer)
    person = viewer.matcher.person if viewer.matcher else None
    trends = await read_trends(session, person.wanted, viewer.skills) if person else None
    return InsightsOut(
        market=MarketOut.model_validate(market) if market else None,
        trends=TrendsOut.model_validate(trends) if trends else None,
        progress=ProgressOut.model_validate(await read_progress(session, user.id)),
    )
