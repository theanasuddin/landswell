"""The page that shows whether everything runs."""

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta

import httpcore
import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import Company, ModelCall, ServiceDay
from landswell.db.repositories import write_setting
from landswell.jobs import refresh
from landswell.llm.use import MODELS
from landswell.status.days import KEPT_FOR, SHOWN, look_around, standings
from landswell.status.parts import NAMES, Part
from landswell.tasks import tick
from landswell.tasks.tick import run_tick
from landswell.tasks.trouble import LAST_TICK
from tests.jobs_helpers import add_company

pytestmark = pytest.mark.db
NOW = datetime(2027, 1, 14, 12, 3, tzinfo=UTC)
AN_HOUR, A_DAY = timedelta(hours=1), timedelta(days=1)


@pytest.fixture
async def session(app: FastAPI, db: None) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


async def _now_is(
    session: AsyncSession, settings: Settings, now: datetime = NOW
) -> dict[str, Part]:
    return {each.part.key: each.part for each in await standings(session, settings, now)}


async def _look(
    session: AsyncSession, settings: Settings, now: datetime, *, signs_in: bool = True
) -> int:
    answer = httpx.Response(200, json={"keys": [{"kid": "a"}]}) if signs_in else httpx.Response(502)
    with respx.mock(assert_all_called=False) as net:
        net.get(settings.supabase_jwks_url).mock(return_value=answer)
        async with httpx.AsyncClient() as client:
            return await look_around(session, settings, client, now)


async def test_the_scheduler_is_out_after_half_an_hour(
    session: AsyncSession, settings: Settings
) -> None:
    assert (await _now_is(session, settings))["scheduler"].state == "out"
    for late, state in ((1, "fine"), (10, "partly"), (31, "out")):
        ran_at = NOW - timedelta(minutes=late)
        await write_setting(session, LAST_TICK, ran_at.isoformat())
        scheduler = (await _now_is(session, settings))["scheduler"]
        assert (scheduler.state, scheduler.worked_at) == (state, ran_at)


async def test_one_board_that_moved_is_no_trouble(
    session: AsyncSession, settings: Settings
) -> None:
    for number in range(20):
        await add_company(session, f"harbour-{number}", last_success_at=NOW - AN_HOUR)
    await session.execute(
        update(Company)
        .where(Company.slug == "harbour-0")
        .values(last_success_at=NOW - 3 * A_DAY, last_error="404 at https://boards.example/secret")
    )
    boards = (await _now_is(session, settings))["boards"]
    assert (boards.state, boards.says) == ("fine", "19 of 20 were read within a day.")
    assert boards.worked_at == NOW - AN_HOUR

    few = select(Company.id).where(Company.slug.in_(["harbour-1", "harbour-2"]))
    long_ago = update(Company).values(last_success_at=NOW - 2 * A_DAY, created_at=NOW - 9 * A_DAY)
    await session.execute(long_ago.where(Company.id.in_(few)))
    assert (await _now_is(session, settings))["boards"].state == "partly"
    await session.execute(long_ago)
    assert (await _now_is(session, settings))["boards"].state == "out"


async def test_it_names_the_job_site_that_is_silent(
    session: AsyncSession, settings: Settings
) -> None:
    for name, ats, ago in (("Platsbanken", "platsbanken", 1), ("Himalayas", "himalayas", 30)):
        company = await add_company(session, name.lower(), ats=ats, name=name)
        company.last_success_at = NOW - ago * AN_HOUR
        company.created_at = NOW - 9 * A_DAY
    await session.flush()
    sites = (await _now_is(session, settings))["sites"]
    assert sites.state == "partly"
    assert sites.says == "Nothing new from Himalayas for more than a day."
    await session.execute(update(Company).values(last_success_at=NOW))
    sites = (await _now_is(session, settings))["sites"]
    assert sites.says == "Platsbanken and Himalayas were read within a day."


async def test_models_that_rest(session: AsyncSession, settings: Settings) -> None:
    models = (await _now_is(session, settings))["models"]
    assert (models.state, models.says) == ("fine", "6 of 6 take questions right now.")
    # The router goes by the real time.
    back = datetime.now(UTC) + AN_HOUR
    for number, model in enumerate(MODELS, start=1):
        session.add(
            ModelCall(
                provider=model.provider,
                model=model.name,
                purpose="letter",
                status="rate_limited",
                retry_at=back + number * AN_HOUR,
            )
        )
        await session.flush()
        models = (await _now_is(session, settings))["models"]
        left = len(MODELS) - number
        assert models.state == ("out" if left == 0 else "partly" if left == 1 else "fine")
    assert models.back_at == back + AN_HOUR


async def test_what_ten_minutes_leave_behind(session: AsyncSession, settings: Settings) -> None:
    await write_setting(session, LAST_TICK, NOW.isoformat())
    assert await _look(session, settings, NOW) > 2
    # Still the same ten minutes, and then the next ones.
    assert await _look(session, settings, NOW + timedelta(minutes=6)) == 0
    assert await _look(session, settings, NOW + timedelta(minutes=7), signs_in=False) > 2
    found = await session.scalar(select(ServiceDay).where(ServiceDay.part == "sign_in"))
    assert found is not None
    assert (found.looked, found.worked, found.worked_at) == (2, 1, NOW)

    at = NOW + timedelta(minutes=8)
    parts = {each.part.key: each for each in await standings(session, settings, at)}
    assert parts["sign_in"].part.state == "out"
    assert parts["sign_in"].since == NOW
    days = parts["sign_in"].days
    assert len(days) == SHOWN
    assert (days[-1].day, days[-1].share, days[-2].share) == (NOW.date(), 0.5, None)
    assert parts["scheduler"].days[-1].share == 1.0


async def test_hours_without_the_scheduler_count(session: AsyncSession, settings: Settings) -> None:
    def scheduler(day: date, looked: int) -> ServiceDay:
        at = datetime(day.year, day.month, day.day, tzinfo=UTC)
        return ServiceDay(
            part="scheduler", day=day, looked=looked, worked=looked, first_at=at, looked_at=at
        )

    today = NOW.date()
    # All day, half the day, not at all, and since this midnight.
    session.add_all([scheduler(today - 3 * A_DAY, 144), scheduler(today - 2 * A_DAY, 72)])
    session.add(scheduler(today, 72))
    await session.flush()
    found = next(
        one for one in await standings(session, settings, NOW) if one.part.key == "scheduler"
    )
    assert [day.share for day in found.days[-5:]] == [None, 1.0, 0.5, 0.0, 1.0]


async def test_old_days_go(session: AsyncSession, settings: Settings) -> None:
    await _look(session, settings, NOW)
    await _look(session, settings, NOW + KEPT_FOR + A_DAY)
    assert await session.scalar(select(func.count(ServiceDay.day.distinct()))) == 1


async def test_the_scheduler_looks_around(
    app: FastAPI, client: httpx.AsyncClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tick, "look_around", look_around)
    monkeypatch.setattr(refresh, "WATCHLIST", ())
    with respx.mock(assert_all_called=False) as net:
        net.get(settings.supabase_jwks_url).mock(side_effect=httpcore.ConnectError("Nobody there"))
        net.route(host="test").pass_through()
        summary = await run_tick(app.state.sessionmaker, settings=settings)
    assert summary.errors == []
    services = {one["key"]: one for one in (await client.get("/status")).json()["services"]}
    assert services["scheduler"]["state"] == "fine"
    # It's out, and nobody has seen it work yet.
    signing_in = services["sign_in"]
    assert (signing_in["state"], signing_in["since"]) == ("out", None)
    assert signing_in["days"][-1]["share"] == 0


async def test_anyone_may_open_it(client: httpx.AsyncClient, session: AsyncSession) -> None:
    company = await add_company(session, "harbour", name="Harbour Oy")
    company.last_error = "401 from https://boards.example/?key=secret"
    company.created_at = datetime.now(UTC) - 9 * A_DAY
    await write_setting(session, LAST_TICK, datetime.now(UTC).isoformat())
    await session.commit()
    response = await client.get("/status")
    assert response.status_code == 200
    found = response.json()
    services = {service["key"]: service for service in found["services"]}
    assert services["scheduler"]["state"] == "fine"
    assert services["boards"]["state"] == "out"
    assert all(service["name"] == NAMES[key] for key, service in services.items())
    for private in ("secret", "Harbour", "tick_secret"):
        assert private not in response.text
