"""Claude, ChatGPT and the like: letting one in, what it can do then, and sending it away."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpcore
import httpx
import httpx2
import pytest
import respx
from fastapi import FastAPI
from mcp import Client
from mcp.client.oauth import BrowserAuth
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import func, select, update

from landswell.api import oauth
from landswell.assistants import apps
from landswell.assistants.apps import App, WrongApp, described, is_fine
from landswell.assistants.tools import TOOLS
from landswell.core.limits import Limiter
from landswell.db.models import (
    Application,
    ApplicationEvent,
    ApplicationText,
    Assistant,
    AssistantApp,
    AssistantKey,
    DailyUsage,
    Job,
    Profile,
)
from landswell.db.usage import DAILY_LIMITS
from tests.agent_helpers import FERRIES, PIPELINES, Opening, set_up
from tests.assistant_helpers import (
    ABOUT,
    ADDRESS,
    BACK,
    OLDER,
    SITE,
    VERIFIER,
    Helper,
    about,
    brought,
    challenge,
    wish,
)
from tests.conftest import TokenFactory, auth

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]


@pytest.fixture(autouse=True)
def its_site(monkeypatch: pytest.MonkeyPatch) -> Iterator[respx.Route]:
    monkeypatch.setattr(oauth, "_described", Limiter(30, 3600))
    with respx.mock:
        yield respx.get(ABOUT).mock(return_value=httpx.Response(200, json=about()))


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def helper(client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID) -> Helper:
    return Helper(client, auth(make_token(user_id=user_id)))


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id, PIPELINES, FERRIES)


async def count(app: FastAPI, table: Any) -> int:
    async with app.state.sessionmaker() as session:
        return await session.scalar(select(func.count()).select_from(table)) or 0


async def connected(helper: Helper) -> list[dict[str, Any]]:
    answer = await helper.client.get("/assistants", headers=helper.person)
    assert answer.json()["address"] == ADDRESS
    return answer.json()["connected"]


# The way in


async def test_the_way_in_from_the_address_alone(client: httpx.AsyncClient) -> None:
    """Everything an assistant needs follows from the first answer."""
    shut = await client.post("/mcp", json={})
    assert shut.status_code == 401
    how = shut.headers["www-authenticate"]
    door = f"{SITE}/.well-known/oauth-protected-resource/mcp"
    assert how.startswith("Bearer ")
    assert f'resource_metadata="{door}"' in how
    assert 'scope="read write"' in how

    resource = (await client.get(door.removeprefix(SITE))).json()
    assert (resource["resource"], resource["authorization_servers"]) == (ADDRESS, [SITE])
    assert resource == (await client.get("/.well-known/oauth-protected-resource")).json()
    keys = (await client.get("/.well-known/oauth-authorization-server")).json()
    assert keys["issuer"] == SITE
    assert keys["authorization_endpoint"] == f"{SITE}/connect"
    assert keys["code_challenge_methods_supported"] == ["S256"]
    # Claude only says who it is by its own site when both are there.
    assert keys["client_id_metadata_document_supported"] is True
    assert "none" in keys["token_endpoint_auth_methods_supported"]


async def test_someone_who_opens_the_address(client: httpx.AsyncClient) -> None:
    page = await client.get("/mcp", headers={"Accept": "text/html,*/*"})
    assert (page.status_code, page.headers["location"]) == (303, f"{SITE}/settings#assistants")
    assert (await client.get("/mcp")).status_code == 401


async def test_letting_one_in(helper: Helper, ids: dict[Opening, int]) -> None:
    asked = await helper.asks()
    assert asked.json() == {"name": "Helper", "place": "helper.example.com", "to_change": True}
    answer = brought((await helper.answered()).json()["url"])
    assert (answer["state"], answer["iss"]) == ("where we were", SITE)
    assert await connected(helper) == []

    keys = (await helper.swaps_code(answer["code"])).json()
    assert (keys["token_type"], keys["expires_in"], keys["scope"]) == ("Bearer", 3600, "read write")
    [one] = await connected(helper)
    assert (one["name"], one["place"], one["may_change"]) == ("Helper", "helper.example.com", True)
    helper.keys = keys
    assert "Data Engineer" in await helper.uses("find_jobs", places=["anywhere"])


async def test_a_no_goes_back_too(helper: Helper, app: FastAPI) -> None:
    answer = brought((await helper.answered(let_in=False)).json()["url"])
    assert answer == {"error": "access_denied", "state": "where we were", "iss": SITE}
    assert await count(app, Assistant) == 0


@pytest.mark.parametrize(
    ("more", "said"),
    [
        ({"redirect_uri": "https://elsewhere.example.com/callback"}, "hasn't told us about"),
        ({"code_challenge_method": "plain"}, "isn't safe"),
        ({"code_challenge": ""}, "isn't safe"),
        ({"response_type": "token"}, "isn't safe"),
        ({"resource": "https://elsewhere.example.com/mcp"}, "another place"),
        ({"client_id": "nobody-knows-this-one"}, "don't know this app"),
        ({"client_id": "https://helper.example.com"}, "says nothing about it"),
    ],
)
async def test_nobody_is_sent_back_to(helper: Helper, more: dict[str, str], said: str) -> None:
    for answer in (await helper.asks(**more), await helper.answered(**more)):
        assert answer.status_code == 422
        assert said in answer.json()["error"]["message"]


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(200, json=about(client_id="https://elsewhere.example.com/about.json")),
        httpx.Response(200, json=about(redirect_uris=[])),
        httpx.Response(200, json=about(redirect_uris=[BACK, "javascript:alert(1)"])),
        httpx.Response(200, json=[]),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json=about(note="x" * 30_000)),
        httpx.Response(301, headers={"Location": "https://elsewhere.example.com/"}),
        httpx.Response(404),
        httpcore.ConnectError("No way there"),
    ],
)
async def test_an_app_that_describes_itself_badly(
    helper: Helper, its_site: respx.Route, app: FastAPI, reply: Any
) -> None:
    its_site.mock(side_effect=[reply])
    assert (await helper.asks()).json()["error"]["code"] == "wrong_app"
    assert await count(app, AssistantApp) == 0


async def test_its_site_is_read_once_a_day(
    helper: Helper, its_site: respx.Route, app: FastAPI
) -> None:
    await helper.asks()
    await helper.asks()
    assert its_site.call_count == 1
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(AssistantApp).values(read_at=datetime.now(UTC) - timedelta(days=2))
        )
        await session.commit()
    its_site.mock(return_value=httpx.Response(200, json=about(client_name="Helper 2")))
    assert (await helper.asks()).json()["name"] == "Helper 2"


def test_where_people_may_be_sent_back_to() -> None:
    for fine in (
        BACK, "http://localhost:3118/callback", "http://127.0.0.1/callback", "http://[::1]:8/x",
        "cursor://anysphere.cursor-mcp/oauth/callback", "com.example.helper:/callback",
    ):  # fmt: skip
        assert is_fine(fine), fine
    for bad in (
        "http://helper.example.com/callback", "javascript:alert(1)", "javascript://x/%0aalert(1)",
        "data:text/html,x", "file:///etc/hosts", "https://", "https://a:b@example.com/",
        "https://example.com/#x", "https://example.com/ x", "//example.com", "vbscript:x",
        "http://localhost.example.com/", "blob:https://example.com/x", "https://[::1", "",
    ):  # fmt: skip
        assert not is_fine(bad), bad


def test_only_the_port_may_differ() -> None:
    there = App("x", "X", ("http://localhost/callback", "http://127.0.0.1/callback", BACK))
    assert there.may_return_to("http://localhost:3118/callback")
    assert there.may_return_to("http://127.0.0.1:52001/callback")
    for other in (
        "http://localhost:3118/other", "http://localhost:3118/callback?x=1", f"{BACK}?x=1",
        "https://helper.example.com:444/callback", "http://[::1]:1/callback",
    ):  # fmt: skip
        assert not there.may_return_to(other), other


def test_what_an_app_is_called() -> None:
    name = described({"client_name": "  Nice\n\u202e app" + "!" * 80, "redirect_uris": [BACK]})[0]
    assert name is not None
    assert name.startswith("Nice app!")
    assert len(name) == 60
    with pytest.raises(WrongApp):
        described({"redirect_uris": BACK})


# Programs that have no page of their own


async def test_an_app_that_tells_us_about_itself(helper: Helper, app: FastAPI) -> None:
    back = "http://127.0.0.1/callback"
    sent = {"client_name": "Editor", "redirect_uris": [back], "scope": "read"}
    answer = await helper.client.post("/oauth/register", json=sent)
    assert answer.status_code == 201
    said = answer.json()
    assert (said["token_endpoint_auth_method"], said["redirect_uris"]) == ("none", [back])

    port = "http://127.0.0.1:50123/callback"
    mine = {"client_id": said["client_id"], "redirect_uri": port}
    assert (await helper.asks(**mine)).json() == {
        "name": "Editor", "place": None, "to_change": True,
    }  # fmt: skip
    keys = await helper.swaps_code(await helper.code(**mine), **mine)
    assert keys.status_code == 200
    assert (await connected(helper))[0]["place"] is None


async def test_apps_that_nobody_lets_in_are_forgotten(helper: Helper, app: FastAPI) -> None:
    await helper.connects()
    sent = {"client_name": "Editor", "redirect_uris": [BACK]}
    await helper.client.post("/oauth/register", json=sent)
    async with app.state.sessionmaker() as session:
        long_ago = datetime.now(UTC) - apps.UNUSED - timedelta(hours=1)
        await session.execute(update(AssistantApp).values(read_at=long_ago))
        await session.commit()
    last = (await helper.client.post("/oauth/register", json=sent)).json()["client_id"]
    async with app.state.sessionmaker() as session:
        assert set(await session.scalars(select(AssistantApp.id))) == {ABOUT, last}


@pytest.mark.parametrize(
    "sent", [b"", b"[]", b"{}", b"x" * 30_000, b'{"redirect_uris": ["http://example.com/"]}']
)
async def test_a_description_that_is_no_use(client: httpx.AsyncClient, sent: bytes) -> None:
    answer = await client.post("/oauth/register", content=sent)
    assert answer.status_code == 400
    assert answer.json()["error"].startswith("invalid_")


async def test_nobody_describes_apps_all_day(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(oauth, "_described", Limiter(1, 3600))
    sent = {"redirect_uris": [BACK]}
    assert (await client.post("/oauth/register", json=sent)).status_code == 201
    late = await client.post("/oauth/register", json=sent)
    assert (late.status_code, late.headers["retry-after"]) == (429, "3600")


# Codes and keys


async def test_a_code_is_good_for_one_app_and_one_time(helper: Helper, app: FastAPI) -> None:
    code = await helper.code()
    for more in (
        {"client_id": "another"},
        {"redirect_uri": "https://helper.example.com/other"},
        {"code_verifier": VERIFIER[::-1]},
    ):
        answer = await helper.swaps_code(code, **more)
        assert (answer.status_code, answer.json()["error"]) == (400, "invalid_grant")
    wrong = await helper.swaps_code(code, resource="https://elsewhere.example.com/mcp")
    assert wrong.json()["error"] == "invalid_target"
    helper.keys = (await helper.swaps_code(code)).json()
    assert await helper.tools()

    # Whoever brings it a second time has stolen it, or was robbed.
    assert (await helper.swaps_code(code)).status_code == 400
    assert (await helper.sends("tools/list")).status_code == 401
    assert await count(app, Assistant) == 0


async def test_codes_and_keys_end(helper: Helper, app: FastAPI) -> None:
    async def later(kind: str) -> None:
        async with app.state.sessionmaker() as session:
            ended = datetime.now(UTC) - timedelta(seconds=1)
            await session.execute(
                update(AssistantKey).where(AssistantKey.kind == kind).values(ends_at=ended)
            )
            await session.commit()

    code = await helper.code()
    await later("code")
    assert (await helper.swaps_code(code)).json()["error"] == "invalid_grant"
    await helper.connects()
    await later("access")
    assert (await helper.sends("tools/list")).status_code == 401
    helper.keys = (await helper.refreshes(helper.keys["refresh_token"])).json()
    assert await helper.tools()
    await later("refresh")
    assert (await helper.refreshes(helper.keys["refresh_token"])).status_code == 400


async def test_a_key_that_comes_back_too_late(helper: Helper, app: FastAPI) -> None:
    await helper.connects()
    first = helper.keys["refresh_token"]
    assert (await helper.refreshes(first, client_id="another")).status_code == 400
    second = (await helper.refreshes(first)).json()
    # An answer can get lost on the way.
    third = (await helper.refreshes(first)).json()
    assert len({first, second["refresh_token"], third["refresh_token"]}) == 3
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(AssistantKey)
            .where(AssistantKey.used_at.is_not(None))
            .values(used_at=datetime.now(UTC) - timedelta(minutes=5))
        )
        await session.commit()
    assert (await helper.refreshes(first)).json()["error"] == "invalid_grant"
    helper.keys = third
    assert (await helper.sends("tools/list")).status_code == 401
    assert await connected(helper) == []


async def test_what_else_the_token_route_hears(helper: Helper) -> None:
    assert (await helper.swaps()).json()["error"] == "unsupported_grant_type"
    assert (await helper.swaps(grant_type="password")).status_code == 400
    assert (await helper.refreshes("lw_never")).json()["error"] == "invalid_grant"
    await helper.connects()
    # A key for one thing doesn't do for another.
    assert (await helper.refreshes(helper.keys["access_token"])).status_code == 400
    helper.keys["access_token"] = helper.keys["refresh_token"]
    assert (await helper.sends("tools/list")).status_code == 401


async def test_we_keep_no_keys(helper: Helper, app: FastAPI) -> None:
    await helper.connects()
    async with app.state.sessionmaker() as session:
        rows = (await session.scalars(select(AssistantKey))).all()
    kept = " ".join(f"{row.digest!r} {row.details}" for row in rows)
    for key in ("access_token", "refresh_token"):
        assert helper.keys[key] not in kept
        assert helper.keys[key].removeprefix("lw_") not in kept


async def test_sending_one_away(
    helper: Helper, client: httpx.AsyncClient, make_token: TokenFactory, app: FastAPI
) -> None:
    await helper.connects()
    [one] = await connected(helper)
    path = f"/assistants/{one['id']}"
    assert (await client.delete(path, headers=auth(make_token()))).status_code == 404
    assert (await client.delete(path, headers=helper.person)).status_code == 204
    assert (await helper.sends("tools/list")).status_code == 401
    assert (await helper.refreshes(helper.keys["refresh_token"])).status_code == 400
    assert (await client.delete(path, headers=helper.person)).status_code == 404
    assert await count(app, AssistantKey) == 0


async def test_one_that_leaves_by_itself(helper: Helper, app: FastAPI) -> None:
    await helper.connects()
    for token in (helper.keys["refresh_token"], "lw_never", ""):
        answer = await helper.client.post("/oauth/revoke", data={"token": token})
        assert answer.status_code == 200
    assert await count(app, Assistant) == 0


async def test_a_key_opens_nothing_else(helper: Helper) -> None:
    """Not their profile's own routes, and not the page that lets others in."""
    await helper.connects()
    key = {"Authorization": f"Bearer {helper.keys['access_token']}"}
    for path in ("/me", "/profile", "/assistants", "/me/export"):
        assert (await helper.client.get(path, headers=key)).status_code == 401, path
    # And the other way round.
    helper.keys = {"access_token": helper.person["Authorization"].removeprefix("Bearer ")}
    assert (await helper.sends("tools/list")).status_code == 401


# What it can do


async def test_one_that_may_only_look(
    helper: Helper, ids: dict[Opening, int], app: FastAPI
) -> None:
    changing = {tool.name for tool in TOOLS if tool.changes}
    await helper.connects(may_change=False)
    assert helper.keys["scope"] == "read"
    assert not set(await helper.tools()) & changing
    assert "let you look" in await helper.fails("save_job", id=ids[FERRIES])
    assert await count(app, Application) == 0
    # The same for one that never asked for more, whatever the person ticks.
    await helper.connects(scope="read")
    assert helper.keys["scope"] == "read"
    await helper.connects(scope="read write openid")
    tools = await helper.tools()
    assert set(tools) == {tool.name for tool in TOOLS}
    for name, tool in tools.items():
        assert tool["annotations"]["readOnlyHint"] is (name not in changing)
        assert tool["inputSchema"]["type"] == "object"


async def test_from_a_search_to_a_letter(
    helper: Helper, ids: dict[Opening, int], app: FastAPI
) -> None:
    await helper.connects()
    job = ids[PIPELINES]
    found = await helper.uses("find_jobs", work="data engineer", places=["anywhere"])
    assert str(job) in found
    assert f"{SITE}/jobs/" in found
    read = await helper.uses("read_jobs", ids=[job], whole_ad=True)
    assert "+ Python" in read
    assert '"""\nData Engineer at Acme, Helsinki, Finland.' in read
    assert "Python" in await helper.uses("read_profile")
    ready = await helper.uses("before_a_letter", id=job)
    assert "How it sounds:" in ready
    assert "isn't on their board" in await helper.uses("read_texts", id=job)
    assert await count(app, Application) == 0

    sent = ["At Some Company I built pipelines in Python and Spark.", "I led nine people there."]
    kept = await helper.uses("keep_letter", id=job, paragraphs=sent)
    assert '"I led nine people there."' in kept
    assert sent[0] not in kept
    async with app.state.sessionmaker() as session:
        letter = (await session.scalars(select(ApplicationText))).one()
        assert (letter.made_by, letter.status, letter.approved_at) == ("Helper", "draft", None)
        assert letter.body.startswith("Dear Acme team,\n\nAt Some Company")
        assert letter.body.endswith("Kind regards,\nTest Person")
    better = await helper.uses("keep_letter", id=job, paragraphs=[sent[0]])
    assert "nine people" not in better
    there = await helper.uses("read_texts", id=job)
    assert sent[0] in there
    assert "Data Engineer" in await helper.uses("read_board")
    async with app.state.sessionmaker() as session:
        letter = (await session.scalars(select(ApplicationText))).one()
        assert letter.previous is not None


async def test_a_letter_in_another_language(
    helper: Helper, ids: dict[Opening, int], app: FastAPI
) -> None:
    await helper.connects()
    said = await helper.uses(
        "keep_letter", id=ids[PIPELINES], greeting="Hei,", goodbye="Ystävällisin terveisin,",
        paragraphs=["Olen rakentanut dataputkia Pythonilla ja Sparkilla neljän vuoden ajan."],
    )  # fmt: skip
    assert "can't check" in said
    async with app.state.sessionmaker() as session:
        letter = (await session.scalars(select(ApplicationText))).one()
        assert letter.body.startswith("Hei,\n\nOlen")
        assert letter.body.endswith("Ystävällisin terveisin,\nTest Person")


async def test_answers_to_a_form(helper: Helper, ids: dict[Opening, int]) -> None:
    await helper.connects()
    job, asked = ids[PIPELINES], "What have you built with Python?"
    answer = "At Some Company I built pipelines in Python and Spark."
    kept = await helper.uses("keep_answer", id=job, question=asked, answer=answer, most_letters=200)
    assert "on their board" in kept
    assert answer in await helper.uses("read_texts", id=job)
    long = await helper.fails("keep_answer", id=job, question=asked, answer=answer, most_letters=20)
    assert "54 characters" in long
    pay = "What are your salary expectations?"
    assert "Only they" in await helper.fails("keep_answer", id=job, question=pay, answer="A lot")


async def test_what_only_they_can_answer_stays_with_them(
    helper: Helper, ids: dict[Opening, int]
) -> None:
    saved = await helper.client.put(f"/jobs/{ids[PIPELINES]}/saved", headers=helper.person)
    path = f"/applications/{saved.json()['id']}/answers"
    pay = "What are your salary expectations?"
    text = (await helper.client.post(path, json={"question": pay}, headers=helper.person)).json()
    await helper.client.put(
        f"/texts/{text['id']}", json={"body": "4,321 euros a month"}, headers=helper.person
    )
    await helper.connects()
    there = await helper.uses("read_texts", id=ids[PIPELINES])
    assert pay in there
    assert "4,321" not in there


async def test_adding_saving_and_moving_a_job(
    helper: Helper, ids: dict[Opening, int], app: FastAPI
) -> None:
    await helper.connects()
    assert "is on their board" in await helper.uses("save_job", id=ids[FERRIES], why="You know it.")
    assert "already" in await helper.uses("save_job", id=ids[FERRIES])
    assert "Moved to applied" in await helper.uses("move_job", id=ids[FERRIES], stage="applied")
    await helper.uses("move_job", id=ids[FERRIES], stage="closed", outcome="no_answer")
    async with app.state.sessionmaker() as session:
        history = (await session.scalars(select(ApplicationEvent))).all()
    assert {(event.stage, event.done_by, event.by_agent) for event in history} == {
        ("saved", "Helper", False), ("applied", "Helper", False), ("closed", "Helper", False),
    }  # fmt: skip
    wrong = await helper.fails("move_job", id=ids[FERRIES], stage="offer", outcome="rejected")
    assert "goes with the stage closed" in wrong

    ad = "We look for someone who keeps our tills running with Python and SQL. " * 5
    sent = {"title": "Till Engineer", "company": "Example Oy", "ad": ad}
    added = await helper.uses("add_job", **sent, location="Turku, Finland")
    assert "Till Engineer at Example Oy" in added
    async with app.state.sessionmaker() as session:
        job = (await session.scalars(select(Job).where(Job.title == "Till Engineer"))).one()
        assert job.added_by is not None
    assert "ad:" in await helper.fails("add_job", **sent | {"ad": "Too short"})


async def test_what_it_hears_when_it_calls_badly(helper: Helper, ids: dict[Opening, int]) -> None:
    await helper.connects()
    assert "no tool" in await helper.fails("send_everything")
    assert "ids:" in await helper.fails("read_jobs", ids=[])
    assert "no open job 999" in await helper.fails("save_job", id=999)
    assert "stage:" in await helper.fails("move_job", id=ids[FERRIES], stage="won")
    # Models send null for what they leave out.
    assert "in all" in await helper.uses("find_jobs", work=None, places=["anywhere"], skip=None)


async def test_a_day_has_an_end(
    helper: Helper, ids: dict[Opening, int], app: FastAPI, user_id: uuid.UUID
) -> None:
    await helper.connects()
    await helper.uses("read_board")
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(DailyUsage)
            .where(DailyUsage.user_id == user_id, DailyUsage.action == "help_assistant")
            .values(used=DAILY_LIMITS["help_assistant"])
        )
        await session.commit()
    assert "tomorrow" in await helper.fails("read_board")


async def test_it_never_hears_how_to_reach_them(
    helper: Helper, ids: dict[Opening, int], app: FastAPI, user_id: uuid.UUID
) -> None:
    async with app.state.sessionmaker() as session:
        profile = await session.get_one(Profile, user_id)
        profile.phone, profile.links = "+358 40 000 0000", ["https://example.com/me"]
        await session.commit()
    await helper.connects()
    letter = "At Some Company I built pipelines.\n\nTest Person\n040 000 0000\ntest@example.com"
    saved = await helper.client.put(f"/jobs/{ids[PIPELINES]}/saved", headers=helper.person)
    path = f"/applications/{saved.json()['id']}/letter"
    sent = await helper.client.put(path, json={"body": letter}, headers=helper.person)
    assert sent.status_code == 200, sent.text
    said = [
        await helper.uses("read_texts", id=ids[PIPELINES]),
        await helper.uses("read_profile"),
        await helper.uses("read_board"),
        await helper.uses("read_jobs", ids=[ids[PIPELINES]], whole_ad=True),
        await helper.uses("before_a_letter", id=ids[PIPELINES]),
    ]
    assert "I built pipelines" in said[0]
    for secret in ("000 0000", "example.com/me", "@", "Test Person"):
        assert not any(secret in each for each in said), secret


async def test_the_demo_has_none(client: httpx.AsyncClient, helper: Helper) -> None:
    assert (await client.get("/assistants")).status_code == 401
    assert (await client.post("/assistants/asked", json=wish())).status_code == 401


# The way the protocol's own client does it


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_with_the_client_of_the_protocol(
    helper: Helper, ids: dict[Opening, int], app: FastAPI, mode: Any
) -> None:
    """It finds its own way from the address, and it's strict about every step."""

    def over_there() -> httpx2.AsyncClient:
        return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app))

    async def in_the_browser(url: str) -> None:
        async with httpx2.AsyncClient() as browser:
            page = (await browser.get(url)).headers["location"]
            assert page.startswith(f"{SITE}/connect?")
            said = brought(page) | {"let_in": True, "may_change": True}
            answer = await helper.client.post(
                "/assistants/answered", json=said, headers=helper.person
            )
            assert answer.status_code == 200, answer.text
            await browser.get(answer.json()["url"])

    with respx.mock(assert_all_called=False) as outside:
        outside.route(host="127.0.0.1").pass_through()
        who = BrowserAuth("Editor", http_client_factory=over_there, open_url=in_the_browser)
        async with (
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), auth=who) as http,
            Client(streamable_http_client(ADDRESS, http_client=http), mode=mode) as it,
        ):
            tools = (await it.list_tools()).tools
            assert {tool.name for tool in tools} == {tool.name for tool in TOOLS}
            said = await it.call_tool("read_board", {})
            assert not said.is_error
    [one] = await connected(helper)
    assert (one["name"], one["place"]) == ("Editor", None)


async def test_an_older_version_of_the_protocol(helper: Helper) -> None:
    await helper.connects()
    headers = {
        "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {helper.keys['access_token']}",
    }
    hello = {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": OLDER, "capabilities": {},
            "clientInfo": {"name": "Helper", "version": "1"},
        },
    }  # fmt: skip
    answer = await helper.client.post("/mcp", json=hello, headers=headers)
    said = answer.json()["result"]
    assert said["protocolVersion"] == OLDER
    assert "Nothing here sends anything" in said["instructions"]
    assert said["serverInfo"]["title"] == "Landswell"
    assert challenge() != VERIFIER
