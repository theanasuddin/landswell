"""The answers to a form, and the look at a CV, that visitors of the demo can watch."""

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, update

from landswell.api import demo as route
from landswell.core.limits import Limiter
from landswell.db.models import DemoRun, DemoVisitor
from landswell.db.usage import DAILY_LIMITS
from landswell.demo import NotKept, answer, playback, tailoring
from landswell.demo.answer import ASKS, Ask, answers_to_record, record_answer
from landswell.demo.stage import ZONE, set_the_stage
from landswell.demo.story import HARBOURS, HER_ANSWERS, WIND
from landswell.demo.tailoring import record_look
from tests.agent_helpers import SAUNAS, add_openings
from tests.conftest import auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import BUSY, code
from tests.letter_helpers import Letters as Browser

pytestmark = pytest.mark.db

SLOW, FRIDAY = ASKS
MADE_FAST = (
    "At Saunavuoro the search for free times took 2 s. I cut it to 300 ms with a better index. "
    "Residents book shared saunas and laundry rooms with it, and I built the service in Python "
    "and FastAPI, with a PostgreSQL database."
)
ON_A_FRIDAY = (
    "I'd ask what they see on the screen and since when. Then I'd look at what we released last "
    "and put the old version back before I look for the reason. I'd ring them again within ten "
    "minutes, even if it isn't fixed yet."
)
MADE_UP = "I led twelve people who made our Kubernetes platform nine times faster."
HEADLINE = "Backend developer, Python and PostgreSQL"
DOCKER = "Moved four services to Docker and set up automated tests that run on every pull request."


@pytest.fixture(autouse=True)
async def stage(db: None, app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(route, "_copies", Limiter(100, 60))
    for pause in ("WORKS", "WORKS_AT_MOST", "READS"):
        monkeypatch.setattr(playback, pause, 0)
    async with app.state.sessionmaker() as session:
        await add_openings(session, SAUNAS)
        await set_the_stage(session, datetime.now(ZONE).date())
        await session.commit()


@pytest.fixture(autouse=True)
def groq() -> Iterator[respx.Route]:
    with respx.mock(assert_all_called=False) as net:
        net.post(CLOUDFLARE).mock(return_value=BUSY)
        yield net.post(GROQ).mock(return_value=model_reply(MADE_FAST))


def tailored(request: httpx.Request) -> httpx.Response:
    """New wordings for two places on her CV, by the numbers that the lines have."""
    said = json.loads(request.content)["messages"][-1]["content"]
    ad, cv = said.split("CV\n", 1)

    def number(lines: str, words: str) -> int:
        found = re.search(rf"^(\d+)\. .*{words}", lines, re.MULTILINE)
        assert found, words
        return int(found[1])

    line = {
        "number": number(cv, "Moved four services"),
        "ad": [number(ad, "automated tests")],
        "text": DOCKER,
    }
    return model_reply({"plan": "Tests.", "headline": HEADLINE, "summary": [], "lines": [line]})


async def visit(client: httpx.AsyncClient) -> Browser:
    response = await client.post("/demo")
    assert response.status_code == 200, response.text
    browser = Browser(client, auth(response.json()["token"]))
    browser.application = await applied_to(browser, HARBOURS.company)
    return browser


async def applied_to(browser: Browser, company: str) -> str:
    board = (await browser.done("GET", "/applications"))["items"]
    return next(each["id"] for each in board if each["job"]["company"]["name"] == company)


async def record_it(app: FastAPI, ask: Ask = SLOW) -> None:
    await record_answer(app.state.sessionmaker, app.state.settings, ask)


async def added(browser: Browser, question: str, room: int | None) -> Any:
    path = f"/applications/{browser.application}/answers"
    return await browser.done("POST", path, question=question, max_chars=room)


# Answers


async def test_both_long_questions_of_the_form(app: FastAPI, groq: respx.Route) -> None:
    assert [ask.max_chars for ask in ASKS] == [600, 800]
    assert (SLOW.own_words, FRIDAY.own_words) == (None, HER_ANSWERS[FRIDAY.question])
    async with app.state.sessionmaker() as session:
        assert await answers_to_record(session) == [SLOW, FRIDAY]
    await record_it(app)
    groq.mock(return_value=model_reply(ON_A_FRIDAY))
    await record_it(app, FRIDAY)
    async with app.state.sessionmaker() as session:
        assert await answers_to_record(session) == []
        assert await answers_to_record(session, datetime.now(UTC) + timedelta(days=31)) == [
            SLOW, FRIDAY,
        ]  # fmt: skip
        kept = await session.get_one(DemoRun, SLOW.goal)
        assert (kept.answer["text"], kept.models) == (MADE_FAST, ["qwen3.8-27b on Groq"])
        # Nothing is left of the copies they were written on.
        assert not await session.scalar(select(func.count()).select_from(DemoVisitor))
        # The checks have learned something, and it wouldn't get past them today.
        made_up = {"text": MADE_UP, "rests_on": {}, "jobs": []}
        await session.execute(
            update(DemoRun).where(DemoRun.goal == SLOW.goal).values(answer=made_up)
        )
        assert await answers_to_record(session) == [SLOW]


@pytest.mark.parametrize(
    ("replies", "why"),
    [
        ([MADE_UP, *[BUSY] * 6], "made fast. \u201cI led twelve people.+"),
        (["ASK: How did you find out?"] * 4, "It asks: How did you find out?"),
        ([BUSY, MADE_FAST], "The answer is by gpt-oss-120b on Groq."),
    ],
)
async def test_only_a_good_one_is_kept(
    app: FastAPI, groq: respx.Route, replies: list[Any], why: str
) -> None:
    groq.side_effect = [
        each if isinstance(each, httpx.Response) else model_reply(each) for each in replies
    ]
    with pytest.raises(NotKept, match=why):
        await record_it(app)
    async with app.state.sessionmaker() as session:
        assert await session.get(DemoRun, SLOW.goal) is None


async def test_a_visitor_watches_an_answer(
    app: FastAPI, client: httpx.AsyncClient, groq: respx.Route, monkeypatch: pytest.MonkeyPatch
) -> None:
    await record_it(app)
    groq.mock(return_value=model_reply(ON_A_FRIDAY))
    await record_it(app, FRIDAY)
    asked = groq.call_count
    monkeypatch.setitem(DAILY_LIMITS, "watch_letter", 2)
    mira = await visit(client)
    assert (await mira.texts())["recorded_answers"] == [
        {"question": SLOW.question, "chars": len(MADE_FAST), "own_words": None},
        {"question": FRIDAY.question, "chars": len(ON_A_FRIDAY), "own_words": FRIDAY.own_words},
    ]
    # There's nothing to watch for another question, for another employer or in less room.
    for question, room in (("Why us?", None), (SLOW.question, 100)):
        other = await added(mira, question, room)
        refused = await mira.ask("POST", f"/texts/{other['id']}/draft", own_words=None)
        assert code(refused) == (403, "demo")
        await mira.ask("DELETE", f"/texts/{other['id']}")
    elsewhere = await applied_to(mira, WIND.company)
    texts = await mira.done("GET", f"/applications/{elsewhere}/texts")
    assert texts["recorded_answers"] == []

    done: dict[Ask, Any] = {}
    for ask in ASKS:
        question = await added(mira, ask.question, ask.max_chars)
        # What they type themselves can't change a recording.
        path, said = f"/texts/{question['id']}/draft", "I'd sail there."
        states = await mira.states(path, own_words=said)
        assert states[0]["status"] == "writing"
        done[ask] = states[-1]
        assert (done[ask]["status"], done[ask]["in_doubt"]) == ("draft", 0)
        assert (done[ask]["tone"], done[ask]["steps"][-1]["status"]) == ("own", "done")
    assert (done[SLOW]["body"], done[SLOW]["own_words"]) == (MADE_FAST, None)
    assert (done[FRIDAY]["body"], done[FRIDAY]["own_words"]) == (ON_A_FRIDAY, FRIDAY.own_words)
    assert groq.call_count == asked
    assert (await mira.texts())["answers_left"] == DAILY_LIMITS["write_answer"]
    refused = await mira.ask("POST", f"/texts/{done[SLOW]['id']}/draft", own_words=None)
    assert code(refused) == (429, "daily_limit")


# Her CV


async def look(app: FastAPI) -> None:
    await record_look(app.state.sessionmaker, app.state.settings)


async def test_a_look_at_her_cv_is_recorded(app: FastAPI, groq: respx.Route) -> None:
    groq.mock(side_effect=tailored)
    async with app.state.sessionmaker() as session:
        assert await tailoring.is_due(session)
    await look(app)
    async with app.state.sessionmaker() as session:
        assert not await tailoring.is_due(session)
        assert await tailoring.is_due(session, datetime.now(UTC) + timedelta(days=31))
        kept = await session.get_one(DemoRun, tailoring.GOAL)
        # What the rules say isn't in it.
        assert [each["after"] for each in kept.answer["changes"]] == [[HEADLINE], [DOCKER]]
        assert kept.models == ["gpt-oss-120b on Groq"]


async def test_a_look_that_is_not_fit_to_be_shown(app: FastAPI, groq: respx.Route) -> None:
    groq.mock(
        return_value=model_reply({"plan": "", "headline": HEADLINE, "summary": [], "lines": []})
    )
    with pytest.raises(NotKept, match="1 new wordings"):
        await look(app)

    def without_the_best(request: httpx.Request) -> httpx.Response:
        return BUSY if b"gpt-oss" in request.content else tailored(request)

    groq.mock(side_effect=without_the_best)
    with pytest.raises(NotKept, match="They're by qwen"):
        await look(app)


async def test_a_visitor_watches_a_look_at_the_cv(
    app: FastAPI, client: httpx.AsyncClient, groq: respx.Route
) -> None:
    mira = await visit(client)
    path = f"/applications/{mira.application}/cv"
    assert (await mira.done("GET", path))["recorded"] is None
    assert code(await mira.ask("POST", path)) == (403, "demo")
    groq.mock(side_effect=tailored)
    await look(app)
    asked = groq.call_count

    before = await mira.done("GET", path)
    assert before["recorded"] == {"application_id": mira.application, "company": HARBOURS.company}
    lines = {change["before"][0]: change for change in before["changes"]}
    search = next(change for was, change in lines.items() if was.startswith("Cut the search"))
    headline = next(change for change in before["changes"] if change["kind"] == "headline")
    await mira.done("PUT", f"{path}/changes/{headline['id']}", state="accepted")

    states = await mira.states(path)
    assert states[0]["status"] == "writing" and states[0]["recorded"]
    after = states[-1]
    assert (after["status"], after["made_by"]) == ("ready", "gpt-oss-120b on Groq")
    found = {change["after"][0]: change["state"] for change in after["changes"] if change["after"]}
    # What they've settled stays, the model's line is there, and the one from before is gone.
    assert found[headline["after"][0]] == "accepted" and HEADLINE not in found
    assert found[DOCKER] == "open" and search["after"][0] not in found
    # Our own rules had another look too.
    assert any(change["kind"] == "skills" for change in after["changes"])
    assert groq.call_count == asked and after["left"] == after["a_day"]
    # The CV for another job says where to find it.
    other = await applied_to(mira, WIND.company)
    there = await mira.done("GET", f"/applications/{other}/cv")
    assert there["recorded"]["application_id"] == mira.application
    refused = await mira.ask("POST", f"/applications/{other}/cv")
    assert code(refused) == (403, "demo")
    assert HARBOURS.company in refused.json()["error"]["message"]
    # Someone who starts over can watch it again.
    await mira.done("DELETE", path)
    assert (await mira.states(path))[-1]["changes"]


def test_what_is_kept_under_which_name() -> None:
    assert answer.FOR == tailoring.FOR == HARBOURS.company
    assert len({ask.goal for ask in ASKS}) == len(ASKS)
