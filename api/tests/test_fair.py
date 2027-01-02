"""A fair part of the free models for everybody."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.api.problems import used_up
from landswell.db.models import DailyUsage, DemoVisitor, ModelCall, Profile
from landswell.db.repositories import get_or_create_profile
from landswell.demo import DEMO_PERSON
from landswell.llm import fair, own
from landswell.llm.fair import COUNTED, LimitReached, PartUsed, part_of, take_one
from tests.conftest import TokenFactory, auth

pytestmark = pytest.mark.db
HOUR = timedelta(hours=1)


@pytest.fixture
async def session(app: FastAPI, db: None) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


async def _someone(session: AsyncSession, *, days_ago: int | None = 0) -> uuid.UUID:
    """Who last asked for a letter some days ago, or never."""
    who = uuid.uuid4()
    await get_or_create_profile(session, who, f"{who.hex[:8]}@example.com")
    if days_ago is not None:
        day = datetime.now(UTC).date() - timedelta(days=days_ago)
        session.add(DailyUsage(user_id=who, action="write_letter", day=day, used=1))
    await session.flush()
    return who


def _asked(who: uuid.UUID | None, share: float, *, ago: timedelta = HOUR) -> list[ModelCall]:
    """Calls that take this much of what all the models take in a day, in ten pieces."""
    return [
        ModelCall(
            user_id=who,
            purpose="write_text",
            provider="groq",
            model=model.name,
            status="ok",
            input_tokens=round((model.tokens_a_day or 0) * share / 10),
            created_at=datetime.now(UTC) - ago,
        )
        for model in COUNTED
        for _ in range(10)
    ]


async def test_someone_alone_has_all_of_it(session: AsyncSession) -> None:
    me = await _someone(session)
    session.add_all(_asked(me, 0.95))
    await session.flush()
    part = await part_of(session, me)
    assert (part.people, part.size, part.back_at) == (1, 1, None)
    assert part.mine == pytest.approx(0.95, abs=0.01)
    await take_one(session, me, "write_letter")


async def test_who_is_here(session: AsyncSession) -> None:
    me = await _someone(session)
    for days_ago in (0, 2, 3, 20):
        await _someone(session, days_ago=days_ago)
    await _someone(session, days_ago=None)
    # Whoever looks around the demo asks no models, and the made-up person is nobody.
    visitor = await _someone(session)
    session.add(DemoVisitor(user_id=visitor, token_hash="boats"))
    session.add(Profile(user_id=DEMO_PERSON))
    await session.flush()
    session.add(
        DailyUsage(user_id=DEMO_PERSON, action="run_agent", day=datetime.now(UTC).date(), used=3)
    )
    await session.flush()
    assert (await part_of(session, me)).people == 3
    assert (await part_of(session, await _someone(session, days_ago=None))).people == 4


async def test_more_than_their_part_while_there_is_plenty(session: AsyncSession) -> None:
    me, *_ = [await _someone(session) for _ in range(5)]
    session.add_all(_asked(me, 0.4))
    await session.flush()
    part = await part_of(session, me)
    assert part.mine > part.size == 0.2
    assert part.back_at is None
    await take_one(session, me, "run_agent")


async def test_when_it_gets_tight_the_rest_is_for_the_others(session: AsyncSession) -> None:
    me, other, third = [await _someone(session) for _ in range(3)]
    session.add_all([*_asked(me, 0.2, ago=20 * HOUR), *_asked(me, 0.2), *_asked(other, 0.2)])
    await session.flush()
    with pytest.raises(PartUsed) as refused:
        await take_one(session, me, "write_letter")
    part = refused.value.part
    assert part.people == 3
    # When some of the first ones are a day old, they're below a third again.
    assert part.back_at is not None
    assert timedelta(hours=3.9) < part.back_at - datetime.now(UTC) < timedelta(hours=4.1)
    said = used_up(refused.value)
    assert (said.status_code, said.code) == (429, "part_used")
    assert said.message == (
        "3 people share the free models, and you've had your part for now. There's more for you "
        "in about 4 hours. With a model of your own, from Settings, you don't have to wait."
    )
    # It took nothing from today's letters, and what asks no model goes on.
    assert await session.get(DailyUsage, (me, "write_letter", datetime.now(UTC).date())) is not None
    await take_one(session, me, "hear_answer")
    for who in (other, third):
        await take_one(session, who, "write_letter")


async def test_a_model_of_ones_own_takes_from_nobody(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    me, _ = [await _someone(session) for _ in range(2)]
    session.add_all(_asked(me, 0.7))
    await session.flush()

    async def chosen(*_: object) -> dict[str, own.Chosen]:
        return {"writing": own.Chosen(name="boats/harbour-2", title="Harbour 2", own=True)}

    monkeypatch.setattr(fair, "read_chosen", chosen)
    await take_one(session, me, "write_letter")
    for action in ("run_agent", "explain_match"):
        with pytest.raises(PartUsed):
            await take_one(session, me, action)


async def test_questions_count_as_well_as_tokens(session: AsyncSession) -> None:
    me = await _someone(session)
    await _someone(session)
    for model in COUNTED[:2]:
        for _ in range(90):
            session.add(
                ModelCall(
                    user_id=me, purpose="run_agent", provider="groq", model=model.name, status="ok"
                )
            )
    # Turned away, and somebody's own.
    for provider, status in (("groq", "rate_limited"), ("openrouter", "ok")):
        for _ in range(50):
            session.add(
                ModelCall(
                    user_id=me, purpose="run_agent", provider=provider, model=COUNTED[2].name,
                    status=status,
                )
            )  # fmt: skip
    await session.flush()
    part = await part_of(session, me)
    assert part.mine == part.everyones == pytest.approx(0.6)
    assert part.back_at is not None


async def test_the_daily_limits_still_hold(session: AsyncSession) -> None:
    me = await _someone(session, days_ago=None)
    for _ in range(8):
        await take_one(session, me, "write_letter")
    with pytest.raises(LimitReached) as refused:
        await take_one(session, me, "write_letter")
    assert used_up(refused.value).code == "daily_limit"


async def test_on_the_pages(
    client: httpx.AsyncClient, session: AsyncSession, make_token: TokenFactory
) -> None:
    me = await _someone(session)
    await _someone(session)
    session.add_all(_asked(me, 0.6))
    await session.commit()
    headers = auth(make_token(me))
    part = (await client.get("/me/shares", headers=headers)).json()["part"]
    assert (part["people"], part["used"]) == (2, pytest.approx(1.2, abs=0.01))
    assert part["back_at"]
    refused = await client.post("/agent/runs", headers=headers, json={"goal": "Find boats"})
    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "part_used"
    assert int(refused.headers["retry-after"]) > 22 * 3600
