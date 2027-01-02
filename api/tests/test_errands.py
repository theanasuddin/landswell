"""Models on someone's own computer: questions that wait for the page that's open there, and who
writes when nobody comes for them."""

import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.api import model_places
from landswell.core.config import Settings
from landswell.core.limits import Limiter
from landswell.core.outside import CannotOpen
from landswell.db.models import ModelCall, ModelErrand
from landswell.llm import elsewhere, errands
from landswell.llm.catalog import Catalog
from landswell.llm.errands import Errands, Hindered, NobodyThere, TookTooLong
from landswell.llm.own import read_chosen, routes_for
from landswell.llm.places import NotAnAddress, Place, read_address, read_address_here
from landswell.llm.providers import GROQ_GPT_OSS_120B
from landswell.llm.router import ask_for_text, time_for
from tests.browser_helpers import OpenPage
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import GROQ, model_reply
from tests.openrouter_helpers import API, PLACES, ROWS
from tests.places_helpers import Company
from tests.test_own_models import Page

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

OLLAMA = "http://localhost:11434"
URL = f"{OLLAMA}/v1/chat/completions"


class Ollama(Company):
    """It has no key, and says how much a model that's loaded can read at once."""

    def __init__(self, *names: str, context: int = 32_768) -> None:
        super().__init__(at=f"{OLLAMA}/v1", key=None, models=[{"id": name} for name in names])
        self.context = context

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/ps":
            loaded = [{"name": each["id"], "context_length": self.context} for each in self.models]
            return httpx.Response(200, json={"models": loaded})
        return super().__call__(request)


@pytest.fixture(autouse=True)
def outside() -> Iterator[None]:
    with respx.mock:
        for path, rows in (("/models", ROWS), ("/endpoints/zdr", PLACES)):
            respx.get(f"{API}{path}").mock(return_value=httpx.Response(200, json={"data": rows}))
        yield


@pytest.fixture(autouse=True)
def quick(app: FastAPI, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    app.state.catalog = Catalog(settings)
    monkeypatch.setattr(model_places, "_tries", Limiter(40, 3600))
    monkeypatch.setattr(errands, "_PAUSE", 0.01)
    monkeypatch.setattr(errands, "PATIENCE", 1.5)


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


@pytest.fixture
def ollama() -> Ollama:
    return Ollama("qwen3.8:14b", "nomic-embed-text:latest")


@pytest.fixture
def there(
    client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID, ollama: Ollama
) -> OpenPage:
    return OpenPage(client, auth(make_token(user_id=user_id)), {OLLAMA: ollama})


@pytest.fixture
def sender(session: AsyncSession, settings: Settings, user_id: uuid.UUID) -> Errands:
    return Errands.by(session, settings, user_id)


async def connect(page: Page, **more: Any) -> str:
    now = await page.done("POST", "/connections", provider="ollama-here", **more)
    return now["connections"][-1]["id"]


async def someone(page: Page) -> None:
    """Their profile has to be there before anything can wait for them."""
    await page.done("PUT", "/choices/writing", name=None)


# Questions on their way


async def test_a_question_goes_there_and_its_answer_comes_back(
    page: Page, there: OpenPage, sender: Errands, session: AsyncSession, ollama: Ollama
) -> None:
    await someone(page)
    async with there.open():
        brought = await sender.send(
            URL, {"Authorization": "Bearer mine"}, {"model": "qwen3.8:14b", "messages": []}, 20
        )

    assert brought.status == 200 and "262,000" in brought.content
    assert ollama.heads[0]["authorization"] == "Bearer mine"
    assert await session.scalar(select(func.count()).select_from(ModelErrand)) == 0


async def test_it_waits_behind_a_lock(
    page: Page, there: OpenPage, sender: Errands, session: AsyncSession
) -> None:
    await someone(page)
    sending = asyncio.create_task(sender.send(URL, {}, {"text": "my whole CV"}, 20))
    await asyncio.sleep(0.2)
    row = (await session.scalars(select(ModelErrand))).one()
    assert row.origin == OLLAMA and b"CV" not in row.sealed_question and row.taken_at is None

    [errand] = await there.look()
    assert (errand["url"], errand["body"]) == (URL, {"text": "my whole CV"})
    assert await there.look() == []
    assert (await there.bring(errand, status=200, content="Söder om Åbo")).status_code == 204
    assert (await sending).content == "Söder om Åbo"
    # Too late for anything else.
    assert (await there.bring(errand, status=200, content="again")).status_code == 204


async def test_nobody_else_gets_it(
    page: Page,
    there: OpenPage,
    sender: Errands,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
) -> None:
    await someone(page)
    other = OpenPage(client, auth(make_token(user_id=uuid.uuid4())))
    sending = asyncio.create_task(sender.send(URL, {}, None, 20))
    await asyncio.sleep(0.1)
    assert await other.look() == []
    # Nor a page that can't reach this program.
    elsewhere_open = OpenPage(client, there.headers, {"http://localhost:1234": Company()})
    assert await elsewhere_open.look() == []
    [errand] = await there.look()
    assert errand["body"] is None
    await other.bring(errand, status=200, content="from a stranger")
    await there.bring(errand, status=404, content="mine", retry_after="5")
    brought = await sending
    assert (brought.status, brought.content) == (404, "mine")
    assert brought.headers == {"retry-after": "5"}


async def test_when_no_page_is_open(page: Page, sender: Errands, session: AsyncSession) -> None:
    await someone(page)
    began = time.monotonic()
    with pytest.raises(NobodyThere):
        await sender.send(URL, {}, None, 60)
    assert time.monotonic() - began < 5
    assert await session.scalar(select(func.count()).select_from(ModelErrand)) == 0


async def test_when_the_page_is_closed_in_the_middle(
    page: Page,
    there: OpenPage,
    sender: Errands,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await someone(page)
    monkeypatch.setattr(errands, "SILENCE", 0.6)
    sending = asyncio.create_task(sender.send(URL, {}, None, 60))
    await asyncio.sleep(0.1)
    [errand] = await there.look()
    # As long as it says that it's at it, we wait.
    for _ in range(4):
        await asyncio.sleep(0.25)
        assert await there.look(working=[errand["id"]]) == []
    assert not sending.done()
    with pytest.raises(NobodyThere):
        await sending


async def test_another_page_goes_on_where_one_was_closed(
    page: Page, there: OpenPage, sender: Errands, monkeypatch: pytest.MonkeyPatch
) -> None:
    await someone(page)
    monkeypatch.setattr(errands, "LEFT", 0.3)
    monkeypatch.setattr(errands, "HANDED_OVER", 0.3)
    sending = asyncio.create_task(sender.send(URL, {}, None, 20))
    await asyncio.sleep(0.1)
    [errand] = await there.look()
    assert await there.look() == []
    # The first page never got it, as it had been closed already.
    await asyncio.sleep(0.4)
    [errand] = await there.look()
    assert await there.look(working=[errand["id"]]) == []
    await asyncio.sleep(0.4)
    [again] = await there.look()
    await there.bring(again, status=200, content="after all")
    assert (await sending).content == "after all"


async def test_when_it_takes_too_long_or_gets_nowhere(
    page: Page, there: OpenPage, sender: Errands, session: AsyncSession
) -> None:
    await someone(page)
    there.seconds = 5
    async with there.open():
        with pytest.raises(TookTooLong):
            await sender.send(URL, {}, None, 0.5)
    there.seconds, there.hindered = 0, "shut"
    async with there.open():
        with pytest.raises(Hindered) as hindered:
            await sender.send(URL, {}, None, 5)
    assert hindered.value.why == "shut"
    assert (await there.bring({"id": uuid.uuid4()})).status_code == 422


async def test_what_was_left_behind_goes_with_the_next_one(
    page: Page, there: OpenPage, sender: Errands, session: AsyncSession, user_id: uuid.UUID
) -> None:
    await someone(page)
    old = datetime.now(UTC) - timedelta(minutes=6)
    session.add(
        ModelErrand(
            id=uuid.uuid4(), user_id=user_id, origin=OLLAMA, sealed_question=b"", ends_at=old
        )
    )
    await session.commit()
    assert await there.look() == []
    async with there.open():
        await sender.send(f"{OLLAMA}/v1/models", {}, None, 5)
    assert await session.scalar(select(func.count()).select_from(ModelErrand)) == 0


async def test_a_page_has_to_say_who_it_is(client: httpx.AsyncClient) -> None:
    assert (await client.get("/models/errands", params={"at": OLLAMA})).status_code == 401
    assert (await client.put(f"/models/errands/{uuid.uuid4()}", json={})).status_code == 401


# Connecting a program, and picking a model there


async def test_connecting_ollama_and_picking_a_model(
    page: Page, there: OpenPage, session: AsyncSession, user_id: uuid.UUID, ollama: Ollama
) -> None:
    await someone(page)
    async with there.open():
        at = await connect(page)
        listed = await page.done("GET", f"/connections/{at}/models")
        assert [each["name"] for each in listed["models"]] == ["qwen3.8:14b"]
        now = await page.done("PUT", "/choices/writing", name="qwen3.8:14b", own=True, at=at)

    [connection] = now["connections"]
    assert (connection["name"], connection["address"]) == ("Ollama", f"{OLLAMA}/v1")
    assert next(each for each in now["work"] if each["kind"] == "writing")["picked"]["at"] == at
    assert "authorization" not in ollama.heads[0]
    # It needn't think for what we ask, and we know how much fits in.
    assert ollama.asked[0]["reasoning_effort"] == "none"
    chosen = (await read_chosen(session, user_id))["writing"]
    assert chosen.manners.context == 32_768


async def test_a_program_that_cuts_off_what_it_reads(page: Page, there: OpenPage) -> None:
    await someone(page)
    there.programs[OLLAMA] = Ollama("qwen3.8:14b", context=4_096)
    async with there.open():
        at = await connect(page)
        answer = await page.ask("PUT", "/choices/writing", name="qwen3.8:14b", own=True, at=at)
        assert answer.status_code == 422
        said = answer.json()["error"]["message"]
        assert "room for 4,096 tokens, and our longest question takes 8,000" in said
        there.programs[OLLAMA] = Ollama("qwen3.8:14b", context=8_192)
        await page.done("PUT", "/choices/writing", name="qwen3.8:14b", own=True, at=at)
        answer = await page.ask("PUT", "/choices/agent", name="qwen3.8:14b", own=True, at=at)
        assert "the agent takes 16,000" in answer.json()["error"]["message"]


@pytest.mark.parametrize(
    ("read_it", "said"),
    [
        (elsewhere._at_ollama, {"models": [{"name": "m:latest", "context_length": 9}]}),
        (
            elsewhere._at_lm_studio,
            {"models": [{"key": "m", "loaded_instances": [{"config": {"context_length": 9}}]}]},
        ),
        (elsewhere._at_llama_cpp, {"default_generation_settings": {"n_ctx": 9}}),
        (elsewhere._at_vllm, {"data": [{"id": "m", "max_model_len": 9}]}),
    ],
)
def test_how_much_fits_in(read_it: Any, said: dict[str, Any]) -> None:
    assert read_it(said, "m") == 9


async def test_connecting_when_something_is_in_the_way(page: Page, there: OpenPage) -> None:
    await someone(page)
    answer = await page.ask("POST", "/connections", provider="ollama-here")
    assert answer.status_code == 422
    assert "Landswell has to be open on the computer that has it" in answer.text
    for hindered, said in (("not_running", "Ollama isn't running"), ("shut", "doesn't let this")):
        there.hindered = hindered
        async with there.open():
            answer = await page.ask("POST", "/connections", provider="ollama-here")
        assert answer.status_code == 422 and said in answer.text, hindered
    for place in ("https://localhost:11434", "http://192.168.1.4:11434", "http://example.com"):
        answer = await page.ask("POST", "/connections", provider="here", place=place)
        assert answer.json()["error"]["code"] == "not_an_address", place


# Who writes


async def test_it_writes_while_the_page_is_open(
    page: Page,
    there: OpenPage,
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    ollama: Ollama,
) -> None:
    await someone(page)
    groq = respx.post(GROQ).mock(return_value=model_reply("From a free one."))
    async with there.open():
        at = await connect(page)
        await page.done("PUT", "/choices/writing", name="qwen3.8:14b", own=True, at=at)
        ollama.answers = ["From my own computer."]
        routes = await routes_for(session, settings, user_id, "writing")
        models = (routes["write_text"][0], GROQ_GPT_OSS_120B)
        question: dict[str, Any] = {
            "system": "Write.", "user": "A line.", "max_output": 600, "min_output": 100,
            "user_id": user_id, "models": models,
        }  # fmt: skip
        answer = await ask_for_text(session, settings, "write_text", **question, seconds=60)
    assert answer.value == "From my own computer." and answer.instead is None
    assert not groq.called

    answer = await ask_for_text(session, settings, "write_text", **question, seconds=60)
    assert answer.value == "From a free one."
    assert answer.instead is not None and answer.instead.endswith(
        "didn't answer: Landswell has to be open on the computer that has it."
    )
    call = (await session.scalars(select(ModelCall).where(ModelCall.status != "ok"))).one()
    assert call.retry_at is not None
    assert timedelta() < call.retry_at - datetime.now(UTC) < timedelta(minutes=1)
    [connection] = (await page.done("GET", "/choices"))["connections"]
    assert connection["trouble"] == "away"
    await session.execute(update(ModelCall).values(retry_at=None))


async def test_a_slow_one_leaves_time_for_the_others(
    page: Page,
    there: OpenPage,
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
) -> None:
    await someone(page)
    respx.post(GROQ).mock(return_value=model_reply("From a free one."))
    async with there.open():
        at = await connect(page)
        await page.done("PUT", "/choices/writing", name="qwen3.8:14b", own=True, at=at)
    routes = await routes_for(session, settings, user_id, "writing")
    mine = routes["write_text"][0]
    answer = await ask_for_text(
        session, settings, "write_text", system="Write.", user="A line.", max_output=600,
        min_output=100, user_id=user_id, models=(mine, GROQ_GPT_OSS_120B), seconds=31,
    )  # fmt: skip
    assert answer.value == "From a free one."
    assert answer.instead is not None and "it took too long" in answer.instead
    assert time_for([mine], 15) == 60 and time_for([mine], 150) == 240
    assert time_for([GROQ_GPT_OSS_120B], 150) == 150


# Addresses


def test_reading_an_address_here() -> None:
    assert read_address_here("localhost:11434").at == (f"{OLLAMA}/v1", OLLAMA)
    assert read_address_here("http://127.0.0.1:1234/v1/chat/completions").at == (
        "http://127.0.0.1:1234/v1",
    )
    for said in ("http://10.0.0.1/v1", "https://localhost/v1", "http://me:pw@localhost:1", "a b"):
        with pytest.raises(NotAnAddress):
            read_address_here(said)
    with pytest.raises(NotAnAddress, match="under This computer"):
        read_address("http://localhost:11434")


async def test_our_server_never_asks_itself() -> None:
    place = Place(uuid.uuid4(), "Here", f"{OLLAMA}/v1")
    with pytest.raises(CannotOpen):
        await elsewhere.list_models(place)
