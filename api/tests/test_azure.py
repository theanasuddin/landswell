"""The two models at Azure: when they're asked, what they may cost, and who doesn't want them."""

import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from pydantic import BaseModel, SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import ModelCall, Preferences
from landswell.llm import fair, own, providers
from landswell.llm.own import Chosen
from landswell.llm.providers import (
    AZURE_DOLLARS_A_DAY,
    AZURE_GPT_41_MINI,
    AZURE_GPT_OSS_120B,
    can_ask,
)
from landswell.llm.router import (
    NobodyMay,
    NoModelAvailable,
    allowed,
    ask,
    ask_for_text,
    models_at_rest,
)
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.matching_helpers import add_person

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

HOST = "https://made-up.openai.azure.com"
AZURE = f"{HOST}/openai/v1/chat/completions"
BUSY = httpx.Response(429, headers={"retry-after": "60"}, json={"error": {"message": "busy"}})
QUESTION: dict[str, Any] = {
    "system": "Be brief.", "user": "Who are you?", "max_output": 500, "min_output": 50,
}  # fmt: skip


class Name(BaseModel):
    name: str


@pytest.fixture
def azure(app: FastAPI, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """The app on a server that has a key for it."""
    changed = settings.model_copy(
        update={"azure_api_key": SecretStr("azure-key"), "azure_endpoint": f"{HOST}/openai/v1"}
    )
    monkeypatch.setitem(app.state._state, "settings", changed)
    return changed


@pytest.fixture
async def session(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


@pytest.fixture
async def me(session: AsyncSession) -> uuid.UUID:
    someone = uuid.uuid4()
    await add_person(session, someone)
    return someone


def _call(
    tokens: tuple[int, int], *, hours_ago: float = 0, model: str = "gpt-oss-120b", **more: Any
) -> ModelCall:
    return ModelCall(
        purpose="run_agent", provider="azure", model=model, status="ok",
        input_tokens=tokens[0], output_tokens=tokens[1],
        created_at=datetime.now(UTC) - timedelta(hours=hours_ago), **more,
    )  # fmt: skip


@pytest.mark.parametrize(
    "pasted",
    [
        f"{HOST}/openai/v1",
        f"{HOST}/",
        "made-up.openai.azure.com",
        f" {HOST}/openai/deployments/gpt-4.1-mini/chat/completions?api-version=2025-01-01\n",
    ],
)
def test_any_of_its_addresses_will_do(pasted: str) -> None:
    assert Settings(azure_endpoint=pasted).azure_endpoint == f"{HOST}/openai/v1"


def test_no_address_is_none() -> None:
    assert Settings(azure_endpoint=" ").azure_endpoint is None


@respx.mock
async def test_it_steps_in_when_groq_is_busy(
    session: AsyncSession, azure: Settings, me: uuid.UUID
) -> None:
    respx.post(GROQ).mock(return_value=BUSY)
    asked = respx.post(AZURE).mock(return_value=model_reply({"name": "Azure"}))

    found = await ask(session, azure, "explain_match", answer=Name, user_id=me, **QUESTION)

    assert (found.value.name, found.model.label) == ("Azure", "gpt-oss-120b on Azure")
    request = asked.calls.last.request
    sent = json.loads(request.content)
    assert request.headers["authorization"] == "Bearer azure-key"
    assert (sent["model"], sent["max_completion_tokens"]) == ("gpt-oss-120b", 500)
    assert sent["reasoning_effort"] == "low" and "max_tokens" not in sent
    assert sent["response_format"]["json_schema"]["strict"] is True


@respx.mock
async def test_without_a_key_nobody_asks_it(
    session: AsyncSession, settings: Settings, me: uuid.UUID
) -> None:
    respx.post(GROQ).mock(return_value=BUSY)
    respx.post(CLOUDFLARE).mock(return_value=model_reply("Hello"))
    found = await ask_for_text(session, settings, "explain_match", user_id=me, **QUESTION)
    assert found.model.provider == "cloudflare"


@respx.mock
@pytest.mark.parametrize(
    "stopped",
    [
        httpx.Response(
            400, json={"error": {"code": "content_filter", "message": "The prompt was filtered"}}
        ),
        model_reply("I can", finish_reason="content_filter"),
    ],
)
async def test_its_filter_sends_us_to_the_next_one(
    session: AsyncSession, azure: Settings, me: uuid.UUID, stopped: httpx.Response
) -> None:
    respx.post(GROQ).mock(return_value=BUSY)
    filtered = respx.post(AZURE).mock(return_value=stopped)
    respx.post(CLOUDFLARE).mock(return_value=model_reply({"name": "Cloudflare"}))

    found = await ask(session, azure, "explain_match", answer=Name, user_id=me, **QUESTION)

    assert found.model.provider == "cloudflare"
    # The same question in another shape would meet the same filter.
    assert filtered.call_count == 1
    assert await models_at_rest(session) == {
        key: until for key, until in (await models_at_rest(session)).items() if key[0] == "groq"
    }


# What it may cost


def test_what_a_letter_costs() -> None:
    assert AZURE_GPT_OSS_120B.costs(6_000, 3_000) == pytest.approx(0.0027)
    assert AZURE_GPT_41_MINI.costs(1_000_000, 1_000_000) == pytest.approx(2.0)


async def test_it_rests_once_the_dollars_of_the_day_are_spent(session: AsyncSession) -> None:
    enough = round(AZURE_DOLLARS_A_DAY / 0.15 * 1_000_000)
    # Yesterday's don't count, however many there were.
    session.add(_call((10 * enough, 0), hours_ago=25))
    session.add(_call((round(enough * 0.9), 0)))
    await session.flush()
    assert await models_at_rest(session) == {}

    # Both are paid for with the same credit.
    session.add(_call((0, 15_000), model="gpt-4.1-mini"))
    await session.flush()
    resting = await models_at_rest(session)
    assert set(resting) == {("azure", "gpt-oss-120b"), ("azure", "gpt-4.1-mini")}
    until = resting["azure", "gpt-oss-120b"]
    assert until.hour == until.minute == 0
    assert timedelta(0) < until - datetime.now(UTC) <= timedelta(days=1)


def test_nobody_asks_a_model_that_is_gone(azure: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    assert AZURE_GPT_41_MINI.last_day == date(2027, 4, 13)

    class Later(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> "Later":
            return cls(2027, 4, 14, tzinfo=tz)

    monkeypatch.setattr(providers, "datetime", Later)
    assert not can_ask(azure, AZURE_GPT_41_MINI)
    assert can_ask(azure, AZURE_GPT_OSS_120B)


async def test_its_dollars_are_a_part_of_what_everyone_shares(
    session: AsyncSession, azure: Settings, me: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    half = round(AZURE_DOLLARS_A_DAY / 0.15 * 1_000_000 / 2)
    session.add(_call((half, 0), user_id=me))
    await session.flush()
    assert (await fair.part_of(session, me)).mine == 0
    monkeypatch.setattr(fair, "get_settings", lambda: azure)
    assert (await fair.part_of(session, me)).mine == pytest.approx(0.5 / 4)


# Who may read what


def _names(now: Any) -> dict[str, bool]:
    return {each["company"]: each["allowed"] for each in now["companies"]}


async def test_a_company_can_be_ruled_out(
    client: httpx.AsyncClient, session: AsyncSession, azure: Settings, make_token: TokenFactory
) -> None:
    me = uuid.uuid4()
    headers = auth(make_token(user_id=me))
    now = (await client.get("/models/choices", headers=headers)).json()
    assert _names(now) == {"groq": True, "cloudflare": True, "azure": True}
    assert now["companies"][2]["models"] == ["gpt-oss-120b", "GPT-4.1 mini"]
    usual = {each["kind"]: [one["title"] for one in each["usual"]] for each in now["work"]}
    assert usual["writing"] == ["Qwen 3.8 27B", "GPT-4.1 mini", "gpt-oss-120b"]
    for kind, name in (("writing", "gpt-4.1-mini"), ("agent", "gpt-oss-120b")):
        picked = await client.put(
            f"/models/choices/{kind}", headers=headers, json={"name": name, "own": False}
        )
        assert picked.status_code == 200, picked.text

    response = await client.put("/models/companies/azure", headers=headers, json={"allowed": False})

    now = response.json()
    assert _names(now) == {"groq": True, "cloudflare": True, "azure": False}
    picks = {each["kind"]: each["picked"] and each["picked"]["name"] for each in now["work"]}
    # Nobody else runs the one for letters. The other one is at Groq and Cloudflare too.
    assert (picks["writing"], picks["agent"]) == (None, "gpt-oss-120b")
    assert [one["title"] for one in now["work"][0]["usual"]] == ["Qwen 3.8 27B", "gpt-oss-120b"]
    gone = await client.put(
        "/models/choices/writing", headers=headers, json={"name": "gpt-4.1-mini", "own": False}
    )
    assert gone.status_code == 404

    response = await client.put("/models/companies/azure", headers=headers, json={"allowed": True})
    assert _names(response.json())["azure"] is True
    refused = select(Preferences.refused_providers).where(Preferences.user_id == me)
    assert await session.scalar(refused) == []


async def test_only_those_that_this_server_asks_are_named(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    headers = auth(make_token())
    now = (await client.get("/models/choices", headers=headers)).json()
    assert _names(now) == {"groq": True, "cloudflare": True}
    wrong = await client.put(
        "/models/companies/openrouter", headers=headers, json={"allowed": False}
    )
    assert wrong.status_code in (404, 422)


@respx.mock
async def test_whoever_is_ruled_out_reads_nothing(
    session: AsyncSession, azure: Settings, me: uuid.UUID
) -> None:
    respx.post(GROQ).mock(return_value=BUSY)
    left_out = respx.post(AZURE).mock(return_value=model_reply("Hello"))
    respx.post(CLOUDFLARE).mock(return_value=model_reply("Hello"))
    await own.let_read(session, azure, me, "azure", yes=False)

    found = await ask_for_text(session, azure, "explain_match", user_id=me, **QUESTION)

    assert (found.model.provider, left_out.called) == ("cloudflare", False)


@respx.mock
async def test_with_everyone_ruled_out_nothing_is_sent(
    session: AsyncSession, azure: Settings, me: uuid.UUID
) -> None:
    for company in providers.SHARED:
        await own.let_read(session, azure, me, company, yes=False)
    with pytest.raises(NobodyMay):
        await ask_for_text(session, azure, "explain_match", user_id=me, **QUESTION)
    # For whoever only knows the usual trouble.
    assert issubclass(NobodyMay, NoModelAvailable)


def test_a_model_of_ones_own_is_always_allowed() -> None:
    mine = Chosen(name="maker/model", title="Model", own=True).as_model(SecretStr("key"))
    assert allowed([mine, AZURE_GPT_OSS_120B], frozenset(providers.SHARED)) == [mine]
    assert allowed([], frozenset(providers.SHARED)) == []
