"""Each service that we rely on, switched off in turn: the models, the storage, the sign-in
service, the web with its job boards and registers, and the mail server.

Everything that can do without it has to go on as if nothing had happened, and whatever can't says
so in a sentence. The database is the only one that nothing works without.
"""

import re
import uuid
from collections.abc import Callable
from functools import partial
from typing import Any

import httpcore
import httpx
import httpx2
import pytest
import respx
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import delete, select, update

from landswell.agent import run
from landswell.agent.models import RoutedModel
from landswell.api import companies
from landswell.core.config import Settings
from landswell.core.db import create_engine, create_sessionmaker
from landswell.core.limits import Limiter
from landswell.db.models import (
    ATS_KINDS,
    SITE_KINDS,
    AgentRun,
    Email,
    Job,
    ModelCall,
    Profile,
    Task,
)
from landswell.demo import DEMO_PERSON
from landswell.emails.outbox import SEND_EMAIL
from landswell.jobs import refresh
from landswell.status.days import look_around
from landswell.tasks import tick
from landswell.tasks.queue import enqueue
from landswell.tasks.tick import run_tick
from landswell.tasks.trouble import last_tick
from tests.agent_helpers import FERRIES, add_openings
from tests.conftest import TEST_SUPABASE_URL, TokenFactory, auth
from tests.cv_helpers import model_reply
from tests.jobs_helpers import add_company
from tests.matching_helpers import add_person
from tests.routes_helpers import filled, ids_of_all
from tests.storage_helpers import Bucket
from tests.test_broken_files import CV, PHOTO, WORD

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

MODELS = ("api.groq.com", "api.cloudflare.com", "openrouter.ai")


def service_of(url: httpx.URL) -> str:
    if url.host in MODELS:
        return "models"
    return "storage" if str(url).startswith(TEST_SUPABASE_URL) else "web"


def _raises(error: Exception) -> Callable[[], httpx.Response]:
    def answer() -> httpx.Response:
        raise error

    return answer


OUT: dict[str, Callable[[], httpx.Response]] = {
    "nobody there": _raises(httpcore.ConnectError("No route")),
    "too late": _raises(httpcore.ReadTimeout("Too slow")),
    "hangs up": _raises(httpcore.RemoteProtocolError("Gone")),
    "an error": lambda: httpx.Response(500, text="<html>Sorry</html>"),
    "busy": lambda: httpx.Response(429, headers={"retry-after": "30"}, json={"error": "busy"}),
    "a page": lambda: httpx.Response(200, html="<html><title>Down for maintenance</title></html>"),
    "nothing": lambda: httpx.Response(200),
    "an empty answer": lambda: httpx.Response(200, json={}),
    "a list": lambda: httpx.Response(200, json=[]),
    "a number": lambda: httpx.Response(200, json=7),
    "not ours": lambda: httpx.Response(200, json={"choices": [None], "result": None, "keys": 1}),
    "another way": lambda: httpx.Response(302, headers={"location": "https://example.com/"}),
}


def _for_the_agent(
    how: Callable[[], httpx.Response],
) -> Callable[[httpx2.Request], httpx2.Response]:
    """The same for the agent's own way to its models."""

    def answer(_: httpx2.Request) -> httpx2.Response:
        try:
            said = how()
        except (httpcore.NetworkError, httpcore.TimeoutException, httpcore.ProtocolError) as exc:
            raise getattr(httpx2, type(exc).__name__)(str(exc)) from exc
        return httpx2.Response(said.status_code, headers=dict(said.headers), content=said.content)

    return answer


AGENTS_MODEL = {name: _for_the_agent(how) for name, how in OUT.items()}


class Outside:
    """Everyone we talk to. `down` is the one that's out, and `how`."""

    def __init__(self, net: respx.MockRouter) -> None:
        self.down, self.how = "", OUT["an error"]
        self.asked: set[str] = set()
        self._ours = Bucket(respx.MockRouter(assert_all_called=False))
        net.route(host="test").pass_through()
        net.route().mock(side_effect=self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        service = service_of(request.url)
        self.asked.add(service)
        if service == self.down:
            return self.how()
        if service == "storage":
            if request.method == "GET":
                return httpx.Response(200, content=CV)
            return self._ours._answer(request)  # pyright: ignore[reportPrivateUsage]
        if service == "models":
            return model_reply({})
        return httpx.Response(404)


# Every route that needs someone else, with what to send, by who that is.
SAID = "We sail boats between the islands."
LONG = f"{SAID} I write Python and SQL for them. " * 8
A_FILE = ("boats.pdf", CV, "application/pdf")
A_WORD_FILE = ("boats.docx", WORD, "application/octet-stream")
A_PHOTO = ("boats.jpg", PHOTO, "image/jpeg")
A_RECORDING = ("boats.webm", b"\x1a\x45\xdf\xa3" + bytes(2_000), "audio/webm")
A_BAR = {"page": 0, "left": 0.1, "top": 0.1, "right": 0.5, "bottom": 0.2}
A_LINK = "https://boats.example.com/jobs/1"
ASKS: dict[str, list[tuple[str, str, dict[str, Any]]]] = {
    "models": [
        ("POST", "/documents/{document_id}/read", {"json": {"method": "model"}}),
        ("POST", "/jobs/look/files", {"files": {"files": A_PHOTO}}),
        ("GET", "/models/offered", {}),
        ("POST", "/models/account", {"json": {"code": "boats", "verifier": "b" * 43}}),
        ("POST", "/jobs/{job_id}/explanation", {}),
        ("POST", "/applications/{application_id}/letter", {"json": {"own_words": SAID}}),
        ("POST", "/texts/{answer_id}/draft", {"json": {"own_words": SAID}}),
        ("POST", "/applications/{application_id}/cv", {}),
        ("POST", "/applications/{application_id}/preparation", {}),
        ("POST", "/interviews/questions/{question_id}/example", {}),
        (
            "POST",
            "/interviews/questions/{question_id}/heard",
            {"files": {"recording": A_RECORDING}},
        ),
        ("POST", "/interviews/questions/{question_id}/tries", {"json": {"answer": LONG}}),
        ("POST", "/agent/runs", {"json": {"goal": "Find me a job with boats"}}),
    ],
    "web": [
        ("POST", "/jobs/look", {"json": {"text": A_LINK}}),
        ("POST", "/companies/look", {"json": {"what": "Boats"}}),
        ("POST", "/companies", {"json": {"url": "https://jobs.lever.co/boats"}}),
        ("POST", "/employers/example/links", {"json": {"url": "https://boats.example.com/about"}}),
        ("POST", "/employers/example/read-up", {}),
    ],
    "storage": [
        ("POST", "/documents", {"files": {"file": A_WORD_FILE}}),
        ("GET", "/documents/{document_id}/file", {}),
        ("POST", "/attachments", {"files": {"files": A_FILE}}),
        ("GET", "/attachments/{attachment_id}/file", {}),
        ("GET", "/attachments/{attachment_id}/pages/1", {}),
        ("PUT", "/attachments/{attachment_id}/bars", {"json": {"bars": [A_BAR]}}),
        ("GET", "/applications/{application_id}/pack/pdf", {}),
        ("GET", "/applications/{application_id}/pack/zip", {}),
        ("DELETE", "/documents/{document_id}", {}),
        ("DELETE", "/attachments/{attachment_id}", {}),
    ],
}

# What they add while everyone is there.
THEIR_OWN: list[tuple[str, str, dict[str, Any]]] = [
    ("document_id", "/documents", {"files": {"file": A_FILE}}),
    ("attachment_id", "/attachments", {"files": {"files": A_PHOTO}}),
    ("answer_id", "/applications/{application_id}/answers", {"json": {"question": "Why boats?"}}),
]


@pytest.mark.parametrize("how", OUT)
async def test_what_needs_someone_who_is_out(
    app: FastAPI, make_token: TokenFactory, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    theirs = await ids_of_all(app)
    async with app.state.sessionmaker() as session:
        await session.execute(update(AgentRun).values(status="done"))
        await session.commit()
    headers = auth(make_token(DEMO_PERSON))
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=True)
    monkeypatch.setattr(companies, "_questions", Limiter(1_000, 60))
    agents_model = httpx2.AsyncClient(transport=httpx2.MockTransport(AGENTS_MODEL[how]))
    monkeypatch.setattr(run, "RoutedModel", partial(RoutedModel, http_client=agents_model))
    with respx.mock(assert_all_called=False) as net:
        outside = Outside(net)
        outside.how = OUT[how]
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            for name, path, sent in THEIR_OWN:
                made = await client.post(filled(path, theirs), headers=headers, **sent)
                theirs[name] = made.json()["id"]
            pack = {"letter": False, "cv": False, "attachments": [theirs["attachment_id"]]}
            path = filled("/applications/{application_id}/pack", theirs)
            assert (await client.put(path, headers=headers, json=pack)).status_code == 200
            for outside.down, asks in ASKS.items():
                for method, path, sent in asks:
                    # Or a model that was out a moment ago wouldn't be asked again.
                    async with app.state.sessionmaker() as session:
                        await session.execute(delete(ModelCall))
                        await session.commit()
                    outside.asked.clear()
                    response = await client.request(
                        method, filled(path, theirs), headers=headers, **sent
                    )
                    case = outside.down, method, path
                    assert outside.down in outside.asked, case
                    assert response.status_code != 500, (case, response.text)
                    assert "server_error" not in response.text, case


async def _tasks(app: FastAPI) -> dict[str, list[Task]]:
    found: dict[str, list[Task]] = {}
    async with app.state.sessionmaker() as session:
        for task in await session.scalars(select(Task).order_by(Task.id)):
            found.setdefault(task.kind, []).append(task)
    return found


@pytest.mark.parametrize("how", OUT)
async def test_the_scheduler_with_everyone_out(
    app: FastAPI, settings: Settings, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    """Every kind of job board and site, the models and the mail server. Nothing gets lost, and it
    tries again later."""
    monkeypatch.setattr(refresh, "WATCHLIST", ())
    monkeypatch.setattr(tick, "look_around", look_around)
    out = settings.model_copy(
        update={
            "smtp_host": "127.0.0.1",
            # Nobody listens there.
            "smtp_port": 9,
            "smtp_username": "landswell@example.com",
            "smtp_password": SecretStr("abcdefghijklmnop"),
        }
    )
    who = uuid.uuid4()
    async with app.state.sessionmaker() as session:
        for number, kind in enumerate((*ATS_KINDS, *SITE_KINDS)):
            await add_company(session, f"boats-{number}", ats=kind)
        ids = await add_openings(session, FERRIES)
        await add_person(session, who)
        await session.execute(update(Profile).values(email="boats@example.com"))
        session.add(
            Email(user_id=who, kind="welcome", key="boats", subject="Boats", plain="", html="")
        )
        await session.commit()
        email = await session.scalar(select(Email.id).where(Email.key == "boats"))
        await enqueue(session, SEND_EMAIL, {"email_id": str(email)}, idempotency_key="boats")
        await session.commit()
    with respx.mock(assert_all_called=False) as net:
        net.route().mock(side_effect=lambda _: OUT[how]())
        summary = await run_tick(app.state.sessionmaker, settings=out, budget_seconds=20)

    tasks = await _tasks(app)
    for email in tasks[SEND_EMAIL]:
        assert (email.status, email.last_error) == ("queued", "We couldn't reach the mail server.")
    boards = tasks[refresh.FETCH_BOARD]
    assert len(boards) == len(ATS_KINDS) + len(SITE_KINDS) + 1
    for board in boards:
        # An empty list is what one of them says when it has no jobs.
        if board.status != "done":
            assert (board.status, board.attempts) == ("queued", 1)
            # In our own words, because people read them in Settings.
            assert re.fullmatch(r"(?:[A-Z][\w.]+|We) [\w', .()]+\.", board.last_error or "")
    # Nothing came as a surprise.
    assert not [said for said in summary.errors if "Error:" in said]
    async with app.state.sessionmaker() as session:
        assert await last_tick(session)
        assert await session.scalar(select(Email.status).where(Email.key == "boats")) == "ready"
        # Nothing closes because its board can't be read.
        assert await session.scalar(select(Job.closed_at).where(Job.id == ids[FERRIES])) is None


async def test_a_chore_that_breaks_leaves_the_others_alone(
    app: FastAPI, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: object, **__: object) -> int:
        raise RuntimeError("Out of order")

    monkeypatch.setattr(refresh, "WATCHLIST", ())
    for name in ("queue_rounds", "expire_abandoned", "count_months", "close_unread_jobs"):
        monkeypatch.setattr(tick, name, broken)
    async with app.state.sessionmaker() as session:
        await add_company(session, "boats")
    with respx.mock(assert_all_called=False) as net:
        net.route().respond(200, json={"jobs": []})
        summary = await run_tick(app.state.sessionmaker, settings=settings)
    assert summary.errors == ["RuntimeError: Out of order"] * 4
    assert (summary.queued, summary.done) == (1, 1)
    async with app.state.sessionmaker() as session:
        assert await last_tick(session)


async def test_without_the_database(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    nobody_there = create_sessionmaker(
        create_engine("postgresql+asyncpg://postgres@127.0.0.1:9/boats")
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(app.state._state, "sessionmaker", nobody_there)
        for path in ("/me", "/jobs", "/health/db", "/numbers"):
            response = await client.get(path, headers=auth(make_token()))
            said = response.json()["error"]["code"]
            assert (response.status_code, said) == (503, "database_unavailable"), path
            assert response.headers["retry-after"] == "60"
        assert (await client.get("/health")).status_code == 200
