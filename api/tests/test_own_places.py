"""Accounts for models at any company, and servers of one's own: connecting them, finding out how
a model there wants to be asked, and who's asked then."""

import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import httpx2
import pytest
import respx
from agents import ModelSettings, ModelTracing
from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.agent.deadline import Deadline
from landswell.agent.models import RoutedModel
from landswell.agent.tools import TOOLS
from landswell.api import model_places
from landswell.core.config import Settings
from landswell.core.limits import Limiter
from landswell.db.models import ModelCall, ModelConnection, Preferences
from landswell.llm import elsewhere
from landswell.llm.catalog import Catalog, short_name
from landswell.llm.formats import Manners
from landswell.llm.own import read_chosen, routes_for
from landswell.llm.places import BY_ID, PROVIDERS, NotAnAddress, Place, address_at, read_address
from landswell.llm.router import NoModelAvailable, ask, ask_for_text
from landswell.llm.trouble import Trouble, trouble_with
from tests.agent_helpers import World
from tests.agent_helpers import chat as agents_chat
from tests.conftest import TokenFactory, auth
from tests.openrouter_helpers import API, PLACES, ROWS, connected
from tests.places_helpers import ANTHROPIC, GOOD_KEY, NEWER, Company, error
from tests.test_own_models import Page, picks

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]


class Said(BaseModel):
    said: str


@pytest.fixture(autouse=True)
def outside() -> Iterator[None]:
    with respx.mock:
        for path, rows in (("/models", ROWS), ("/endpoints/zdr", PLACES)):
            respx.get(f"{API}{path}").mock(return_value=httpx.Response(200, json={"data": rows}))
        yield


@pytest.fixture(autouse=True)
def fresh(app: FastAPI, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    app.state.catalog = Catalog(settings)
    monkeypatch.setattr(model_places, "_tries", Limiter(40, 3600))


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def session(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


@pytest.fixture
def page(client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID) -> Page:
    return Page(client, auth(make_token(user_id=user_id)))


async def connect(page: Page, provider: str = "openai", **more: Any) -> str:
    """The id of the connection."""
    sent = {"provider": provider, "key": GOOD_KEY} | more
    now = await page.done("POST", "/connections", **sent)
    return now["connections"][-1]["id"]


async def pick(page: Page, at: str, name: str, kind: str = "writing") -> Any:
    return await page.done("PUT", f"/choices/{kind}", name=name, own=True, at=at)


# Connecting


async def test_the_list_of_places(page: Page) -> None:
    there = (await page.done("GET", "/places"))["providers"]
    assert [each["name"] for each in there[:3]] == ["OpenAI", "Anthropic", "Google Gemini"]
    assert [each["id"] for each in there if each["needs"] and not each["here"]] == [
        "azure",
        "bedrock",
    ]
    assert [each["name"] for each in there if each["here"]] == [
        "Ollama",
        "LM Studio",
        "Another program",
    ]
    for provider in PROVIDERS:
        if provider.here:
            continue
        said = {"resource": "mine", "region": "eu-north-1"}.get(provider.needs or "")
        assert address_at(provider, said).startswith("https://")
        assert provider.keys_at.startswith("https://") and "—" not in provider.name


async def test_connecting_one(page: Page, session: AsyncSession, user_id: uuid.UUID) -> None:
    company = Company().open()
    answer = await page.ask("POST", "/connections", provider="openai", key=f" {GOOD_KEY}\n")

    assert answer.status_code == 200 and GOOD_KEY not in answer.text
    [connection] = answer.json()["connections"]
    assert (connection["name"], connection["speaks"]) == ("OpenAI", "responses")
    assert connection["address"] == "https://api.openai.com/v1" and connection["said"] is None
    assert company.paths == ["/models"]
    assert company.heads[0]["authorization"] == f"Bearer {GOOD_KEY}"
    kept = await session.scalar(select(ModelConnection.sealed_key))
    assert kept and GOOD_KEY.encode() not in kept
    everything = await page._client.get("/me/export", headers=page.headers)
    assert GOOD_KEY not in everything.text and "sealed_key" not in everything.text


@pytest.mark.parametrize(
    "answer",
    [
        error(401, "Incorrect API key provided."),
        # Google.
        httpx.Response(400, json=[{"error": {"message": "API key not valid. Please pass one."}}]),
    ],
)
async def test_a_wrong_key_is_not_kept(
    page: Page, session: AsyncSession, answer: httpx.Response
) -> None:
    respx.get("https://api.openai.com/v1/models").mock(return_value=answer)
    refused = await page.ask("POST", "/connections", provider="openai", key="sk-wrong")
    assert refused.status_code == 422
    problem = refused.json()["error"]
    assert problem["fields"] == [{"path": "key", "message": "OpenAI doesn't accept this key."}]
    assert await session.scalar(select(ModelConnection.id)) is None


@pytest.mark.parametrize(
    ("sent", "field"),
    [
        ({"provider": "openai"}, "key"),
        ({"provider": "openai", "key": "two words"}, "key"),
        ({"provider": "openai", "key": "sk-1\r\nHost: elsewhere.example"}, "key"),
        ({"provider": "nobody", "key": "k"}, "provider"),
        ({"provider": "azure", "key": "k", "place": "https://evil.example"}, "place"),
        ({"provider": "bedrock", "key": "k", "place": "evil.example/"}, "place"),
        ({"provider": "custom", "place": "http://models.example.com/v1"}, "place"),
        ({"provider": "custom", "place": "https://localhost/v1"}, "place"),
        ({"provider": "custom", "place": "https://models.example.com:22/v1"}, "place"),
        ({"provider": "custom", "place": "https://a.example.com/v1", "header": "Host"}, "header"),
        ({"provider": "custom", "place": "https://a.example.com/v1", "header": "a: b"}, "header"),
    ],
)
async def test_what_cannot_be_connected(page: Page, sent: dict[str, Any], field: str) -> None:
    answer = await page.ask("POST", "/connections", **sent)
    assert answer.status_code == 422, answer.text
    assert answer.json()["error"]["fields"][0]["path"] == field


def test_addresses() -> None:
    azure, bedrock = BY_ID["azure"], BY_ID["bedrock"]
    assert address_at(azure, "https://mine.openai.azure.com/openai/deployments/x?a=1") == (
        "https://mine.openai.azure.com/openai/v1"
    )
    assert address_at(azure, "mine") == "https://mine.openai.azure.com/openai/v1"
    assert address_at(bedrock, " EU-north-1 ") == "https://bedrock-mantle.eu-north-1.api.aws/v1"
    there = read_address("models.example.com/")
    assert there.at == ("https://models.example.com/v1", "https://models.example.com")
    there = read_address("https://Models.example.com:8443/api/v2/messages")
    assert (there.at, there.speaks) == (("https://models.example.com:8443/api/v2",), "messages")
    for wrong in ("", "models", "https://u:p@models.example.com", "ftp://a.example.com", "a b.com",
                  "https://a.example.com:99999/v1", "https://a.example.com/v1?key=1"):  # fmt: skip
        with pytest.raises(NotAnAddress):
            read_address(wrong)


async def test_a_server_of_their_own(page: Page) -> None:
    # It has no key, no version in its address and no name that we'd know.
    server = Company("https://models.example.com", key=None, models=[{"id": "gpt-oss:20b"}]).open()
    now = await page.done("POST", "/connections", provider="custom", place="models.example.com")
    [connection] = now["connections"]
    assert server.paths == ["/v1/models", "/models"]
    assert "authorization" not in server.heads[-1]
    assert (connection["name"], connection["address"]) == (
        "models.example.com", "https://models.example.com",
    )  # fmt: skip

    hers = {"place": "https://models.example.com/v3/messages", "name": " My  server ", "key": "k"}
    server.key, server.at = "k", "https://models.example.com/v3"
    now = await page.done("POST", "/connections", provider="custom", header="X-Key", **hers)
    assert (now["connections"][1]["name"], now["connections"][1]["speaks"]) == (
        "My server", "messages",
    )  # fmt: skip


async def test_a_new_key_and_ten_at_most(
    page: Page, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    company = Company().open()
    at = await connect(page)
    before = await session.scalar(select(ModelConnection.sealed_key))
    company.key = "sk-another"
    assert (await page.ask("PUT", f"/connections/{at}", key="sk-wrong")).status_code == 422
    await page.done("PUT", f"/connections/{at}", key="sk-another")
    assert await session.scalar(select(ModelConnection.sealed_key)) != before

    monkeypatch.setattr("landswell.llm.connections.MOST", 2)
    await connect(page, key="sk-another")
    full = await page.ask("POST", "/connections", provider="openai", key="sk-another")
    assert (full.status_code, full.json()["error"]["code"]) == (409, "too_many_connections")


async def test_trying_forever(page: Page, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(model_places, "_tries", Limiter(1, 3600))
    Company().open()
    at = await connect(page)
    assert (await page.ask("GET", f"/connections/{at}/models")).status_code == 429


async def test_nobody_elses(page: Page, client: httpx.AsyncClient, make_token: Any) -> None:
    Company().open()
    at = await connect(page)
    other = Page(client, auth(make_token(user_id=uuid.uuid4())))
    for method, path, body in (
        ("GET", f"/connections/{at}/models", {}),
        ("PUT", f"/connections/{at}", {"key": "k"}),
        ("DELETE", f"/connections/{at}", {}),
    ):
        assert (await other.ask(method, path, **body)).status_code == 404
    taken = await other.ask("PUT", "/choices/writing", name="gpt", own=True, at=at)
    assert taken.status_code == 409


# What's there


async def test_what_there_is(page: Page) -> None:
    models = [
        {"id": "gpt-4.1-mini", "created": 1_700_000_000},
        {"id": "text-embedding-3-large", "created": 1_790_000_000},
        {"id": "deepseek-v4.1-flash-1214", "created": 1_798_000_000},
        {"id": "whisper-1", "created": 1_600_000_000},
        {"id": "gpt-5.6-realtime", "created": 1_795_000_000},
        {"id": "claude-sonnet-5-6-20270101", "created": 1_797_000_000, "type": "model"},
        {"id": "a-picture", "type": "image"},
        "nonsense",
    ]
    Company(models=models).open()  # type: ignore[arg-type]
    at = await connect(page)
    there = await page.done("GET", f"/connections/{at}/models")
    assert there["models"] == [
        {"name": "deepseek-v4.1-flash-1214", "title": "DeepSeek V4.1 Flash 1214", "strength": 40},
        {"name": "claude-sonnet-5-6-20270101", "title": "Claude Sonnet 5.6", "strength": 59},
        {"name": "gpt-4.1-mini", "title": "gpt-4.1-mini", "strength": None},
    ]
    assert there["strongest"] == "claude-sonnet-5-6-20270101"


async def test_some_do_not_say(page: Page) -> None:
    Company("https://mine.openai.azure.com/openai/v1", models=[{"id": "gpt-5.6"}]).open()
    at = await connect(page, "azure", place="mine.openai.azure.com")
    # That's everything one could deploy there, not what they have.
    assert (await page.done("GET", f"/connections/{at}/models"))["models"] == []


@pytest.mark.parametrize(
    "name",
    ["openai/gpt-oss-120b", "accounts/fireworks/models/gpt-oss-120b", "gpt-oss:120b",
     "openai.gpt-oss-120b", "gpt-oss-120b-2026-08-05"],
)  # fmt: skip
def test_one_name_for_all(name: str) -> None:
    assert short_name(name) == "gpt-oss-120b"


# Picking a model


@pytest.mark.parametrize("speaks", ["chat", "responses", "messages"])
@pytest.mark.parametrize(
    ("name", "learned"),
    [
        ("gpt-5.6", {}),
        ("no-effort", {"without": ("effort",)}),
        ("no-heat", {"without": ("temperature",)}),
        ("short", {"most": 4096}),
        ("no-json", {"shape": "words"}),
    ],
)
async def test_how_a_model_wants_to_be_asked(
    speaks: Any, name: str, learned: dict[str, Any]
) -> None:
    company = Company("https://models.example.com/v1").open()
    place = Place(uuid.uuid4(), "Somewhere", company.at, speaks)
    company.key = None
    manners = await elsewhere.learn(place, name, name, tools=True)
    if name == "no-heat" and speaks == "messages":
        # That format never has one.
        learned = {}
    assert manners == Manners(**learned)
    asked = len(company.asked)
    # The next one goes through at once.
    assert await elsewhere.learn(place, name, name, tools=False)
    company.asked.clear()
    question = elsewhere.Question(name, [{"role": "user", "content": "Hi"}], 9_000)
    await elsewhere.ask(place, manners, question, seconds=5)
    assert len(company.asked) == 1 and asked >= 3


async def test_another_format_for_one_model() -> None:
    company = Company("https://mine.openai.azure.com/openai/v1").open()
    place = Place(uuid.uuid4(), "Azure", company.at, "chat")
    company.key = None
    manners = await elsewhere.learn(place, "only-responses", "GPT-5.6", tools=True)
    assert manners == Manners(speaks="responses")
    assert company.paths[-1] == "/responses"


async def test_their_model_writes(
    page: Page, session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    company = Company(ANTHROPIC).open()
    at = await connect(page, "anthropic")
    now = await pick(page, at, "claude-sonnet-5-6")
    assert picks(now)["writing"] == "Claude Sonnet 5.6"
    assert now["work"][0]["picked"]["at"] == at
    company.answers = ["Dear all,", '{"said": "yes"}']

    routes = await routes_for(session, settings, user_id, "writing")
    question: dict[str, Any] = {
        "system": "Write.", "user": "A letter.", "max_output": 800, "min_output": 100,
        "user_id": user_id,
    }  # fmt: skip
    answer = await ask_for_text(
        session, settings, "write_text", models=routes["write_text"], temperature=0.6, **question
    )
    assert (answer.value, answer.model.label) == (
        "Dear all,", "claude-sonnet-5-6 on Anthropic",
    )  # fmt: skip
    body = company.asked[-1]
    assert body["max_tokens"] == 4_800 and "temperature" not in body
    assert company.heads[-1]["x-api-key"] == GOOD_KEY
    assert company.heads[-1]["anthropic-version"] == "2026-10-21"

    told = await ask(
        session, settings, "fix_letter", answer=Said, models=routes["fix_letter"], **question
    )
    assert told.value.said == "yes"
    calls = list(await session.scalars(select(ModelCall).order_by(ModelCall.id)))
    assert {call.provider for call in calls} == {f"own:{uuid.UUID(at).hex[:8]}"}
    assert (calls[0].input_tokens, calls[0].output_tokens) == (100, 20)


async def test_one_for_everything_is_asked_once(page: Page) -> None:
    company = Company().open()
    at = await connect(page)
    await pick(page, at, "gpt-5.6", "agent")
    asked = len(company.asked)
    for kind in ("writing", "cv", "interview"):
        now = await pick(page, at, "gpt-5.6", kind)
    assert set(picks(now).values()) == {"gpt-5.6"} and len(company.asked) == asked == 3


@pytest.mark.parametrize(
    ("name", "kind", "code", "said"),
    [
        ("no-such-model", "writing", "model_silent", "no model of that name"),
        ("vague", "writing", "no_use", "doesn't keep to the form"),
        ("no-tools", "agent", "no_use", "doesn't use the tools"),
        (" ", "writing", "not_found", "isn't on the list"),
    ],
)
async def test_what_cannot_be_picked(
    page: Page, name: str, kind: str, code: str, said: str
) -> None:
    Company().open()
    at = await connect(page)
    answer = await page.ask("PUT", f"/choices/{kind}", name=name, own=True, at=at)
    problem = answer.json()["error"]
    assert (answer.status_code >= 400, problem["code"]) == (True, code)
    assert said in problem["message"]
    assert picks(await page.done("GET", "/choices"))[kind] is None


async def test_when_it_goes_silent(
    page: Page, session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    company = Company().open()
    at = await connect(page)
    await pick(page, at, "gpt-5.6")
    company.answers = [error(429, "You exceeded your current quota, please check your plan.")]
    groq = respx.post("https://api.groq.com/openai/v1/chat/completions").mock(
        return_value=httpx.Response(
            200, json={"choices": [{"message": {"content": "Dear all,"}, "finish_reason": "stop"}]}
        )
    )
    routes = await routes_for(session, settings, user_id, "writing")
    question: dict[str, Any] = {
        "system": "Write.", "user": "A letter.", "max_output": 800, "min_output": 100,
        "user_id": user_id, "models": routes["write_text"],
    }  # fmt: skip
    answer = await ask_for_text(session, settings, "write_text", **question)
    assert answer.model.provider == "groq" and groq.called
    no_credit = "gpt-5.6 didn't answer: your account at OpenAI has no credit or no free use left."
    assert answer.instead == no_credit
    [connection] = (await page.done("GET", "/choices"))["connections"]
    assert (connection["trouble"], connection["said"]) == ("no_credit", no_credit)

    # And with everyone else ruled out.
    await session.execute(
        update(Preferences).values(refused_providers=["groq", "cloudflare", "azure"])
    )
    await session.execute(text("delete from app.model_calls"))
    await session.commit()
    company.answers = [error(500, "Oh no")]
    with pytest.raises(NoModelAvailable) as silence:
        await ask_for_text(session, settings, "write_text", **question)
    assert silence.value.instead == "gpt-5.6 didn't answer: something went wrong at OpenAI."


async def test_taking_it_away_again(
    page: Page, session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    Company().open()
    at = await connect(page)
    await connected(session, settings, user_id, "cv")
    await pick(page, at, "gpt-5.6")
    # OpenRouter going leaves the others alone, and the other way round.
    now = await page.done("DELETE", "/account")
    assert (picks(now)["cv"], picks(now)["writing"]) == (None, "gpt-5.6")
    await connected(session, settings, user_id, "cv")
    now = await page.done("DELETE", f"/connections/{at}")
    assert (picks(now)["cv"], picks(now)["writing"]) == ("Claude Sonnet 5.6", None)
    assert now["connections"] == []
    assert list(await read_chosen(session, user_id)) == ["cv"]


# The agent


@pytest.mark.parametrize(
    ("provider", "at"), [("anthropic", ANTHROPIC), ("google", BY_ID["google"].address)]
)
async def test_the_agent_goes_on_with_what_it_thought(
    app: FastAPI, page: Page, session: AsyncSession, settings: Settings, user_id: uuid.UUID,
    provider: str, at: str,
) -> None:  # fmt: skip
    company = Company(at).open()
    connection = await connect(page, provider)
    await pick(page, connection, "gemini-3.5-pro", "agent")
    company.calls = [("search_jobs", {"why": "To look"})]
    company.answers.clear()
    company.asked.clear()

    routes = await routes_for(session, settings, user_id, "agent")
    others = World(gpt=[agents_chat()])
    model = RoutedModel(
        app.state.sessionmaker, settings, user_id=user_id, deadline=Deadline(60),
        models=routes["run_agent"],
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(others)),
    )  # fmt: skip
    assert model.asks_own

    async def answer(conversation: list[Any]) -> list[Any]:
        response = await model.get_response(
            "Help", conversation, ModelSettings(), list(TOOLS), None, [], ModelTracing.DISABLED
        )
        assert response.usage.input_tokens == 100
        return response.to_input_items()

    talk: list[Any] = [{"role": "user", "content": "Find jobs"}]
    talk += await answer(talk)
    called = next(item for item in talk if item.get("type") == "function_call")
    assert called["name"] == "search_jobs"
    talk.append({"type": "function_call_output", "call_id": called["call_id"], "output": "None."})
    talk += await answer(talk)

    second = company.asked[-1]
    if provider == "anthropic":
        thought, use = second["messages"][1]["content"]
        assert (thought["type"], thought["signature"]) == ("thinking", "signed")
        assert use["name"] == "search_jobs"
    else:
        [call] = second["messages"][2]["tool_calls"]
        assert call["extra_content"]["google"]["thought_signature"] == "signed 0"
        assert second["messages"][2]["reasoning_content"] == "I should look."
    assert not others.asked

    # Someone else carries on without any of that.
    company.answers = [error(401, "Incorrect API key provided")]
    talk.append({"role": "user", "content": "And now?"})
    heard: list[str] = []

    async def hear(why: str) -> None:
        heard.append(why)

    model._on_silence = hear
    await model.get_response(
        "Help", talk, ModelSettings(), list(TOOLS), None, [], ModelTracing.DISABLED
    )
    assert heard == [
        f"gemini-3.5-pro didn't answer: {BY_ID[provider].name} doesn't accept the key."
    ]
    assert "signed" not in str(others.asked)


# What they say when something's wrong


@pytest.mark.parametrize(
    ("error", "trouble"),
    [
        ("400: Your credit balance is too low to access the Anthropic API.", "no_credit"),
        ("429: insufficient_quota You exceeded your current quota", "no_credit"),
        ("402: Insufficient Balance", "no_credit"),
        ("400: INVALID_ARGUMENT API key not valid. Please pass a valid API key.", "disconnected"),
        ("401: invalid x-api-key", "disconnected"),
        ("403: Project `p` does not have access to model `gpt-5.6`", "nobody"),
        ("404: DeploymentNotFound The API deployment does not exist", "nobody"),
        ("400: The requested model 'x' is not supported by any provider you have", "nobody"),
        ("403: Forbidden", "flagged"),
        ("429: Rate limit reached", "busy"),
        ("400: Extra inputs are not permitted: missing required field max_tokens", "failed"),
        ("400: Unsupported parameter: 'temperature' is not supported with this model.", "failed"),
        (f"400: {NEWER}", "failed"),
        ("500: Oh no", "failed"),
    ],
)
def test_trouble(error: str, trouble: Trouble) -> None:
    assert trouble_with("refused", error, elsewhere=True) == trouble
