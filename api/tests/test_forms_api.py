"""The form behind an application's ad in the API, and the questions that come out of it."""

import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import update

from landswell.api.adding import open_outside
from landswell.core.outside import Outside
from landswell.db.models import Job, JobForm
from landswell.letters.store import MAX_QUESTIONS
from tests.agent_helpers import PIPELINES, SAUNAS, Opening, set_up
from tests.conftest import TokenFactory, auth
from tests.letter_helpers import Letters, code
from tests.web_helpers import Sites

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

WHY = "Why do you want to move our data?"
SALARY = "What is your salary expectation?"
PROUD = "Tell us about a pipeline you're proud of."
QUESTIONS = [
    {"label": "First Name", "required": True, "fields": [{"type": "input_text"}]},
    {"label": "Resume", "required": True, "fields": [{"type": "input_file"}]},
    {"label": WHY, "required": True, "fields": [{"type": "textarea"}]},
    {"label": SALARY, "required": True, "fields": [{"type": "input_text"}]},
    {
        "label": "Do you need a visa?",
        "required": False,
        "fields": [{"type": "multi_value_single_select", "values": [{"label": "Yes"}]}],
    },
]


@pytest.fixture(autouse=True)
def board() -> Iterator[respx.Route]:
    """What Greenhouse says about any job."""
    with respx.mock:
        yield respx.get(host="boards-api.greenhouse.io").respond(json={"questions": QUESTIONS})


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    async def nothing() -> AsyncIterator[Outside]:
        async with Outside(Sites({})) as outside:
            yield outside

    app.dependency_overrides[open_outside] = nothing
    return await set_up(app, user_id, PIPELINES, SAUNAS)


@pytest.fixture
async def mine(
    client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID, ids: dict[Opening, int]
) -> Letters:
    mine = Letters(client, auth(make_token(user_id=user_id)))
    mine.application = (await mine.done("PUT", f"/jobs/{ids[PIPELINES]}/saved"))["id"]
    return mine


async def look(mine: Letters) -> Any:
    return await mine.done("GET", f"/applications/{mine.application}/form")


async def paste(mine: Letters, text: str) -> Any:
    return await mine.done("POST", f"/applications/{mine.application}/form", text=text)


async def add(mine: Letters, *questions: str) -> httpx.Response:
    path = f"/applications/{mine.application}/questions"
    return await mine.ask("POST", path, questions=[{"question": each} for each in questions])


async def test_what_the_form_asks(mine: Letters, board: respx.Route) -> None:
    found = await look(mine)
    assert (found["board"], found["problem"]) == ("Greenhouse", None)
    assert found["url"].startswith("https://job-boards.greenhouse.io/acme/jobs/")
    form = found["form"]
    assert (form["cv"], form["letter"], form["files"], form["by_hand"]) == (
        "required",
        None,
        [],
        None,
    )
    assert [(each["question"], each["part"], each["added"]) for each in form["fields"]] == [
        ("First Name", "details", False),
        (WHY, "write", False),
        (SALARY, "you", False),
        ("Do you need a visa?", "pick", False),
    ]
    assert form["fields"][2]["why"] == "Only you know what you'd like to earn."
    # The next one who looks doesn't ask the board again.
    assert board.call_count == 1
    assert await look(mine) == found
    assert board.call_count == 1


async def test_a_form_gets_old(mine: Letters, app: FastAPI, board: respx.Route) -> None:
    async def aged(by: timedelta) -> None:
        async with app.state.sessionmaker() as session:
            await session.execute(update(JobForm).values(read_at=datetime.now(UTC) - by))
            await session.commit()

    await look(mine)
    await aged(timedelta(days=8))
    board.respond(json={"questions": QUESTIONS[:2]})
    assert len((await look(mine))["form"]["fields"]) == 1
    assert board.call_count == 2

    # A board with a bad day doesn't cost us what we knew, and gets some peace.
    await aged(timedelta(days=8))
    board.respond(500)
    for _ in range(2):
        found = await look(mine)
        assert (len(found["form"]["fields"]), found["problem"]) == (1, None)
    assert board.call_count == 3


async def test_a_board_that_does_not_answer(mine: Letters, board: respx.Route) -> None:
    board.respond(500)
    for _ in range(2):
        found = await look(mine)
        assert (found["board"], found["form"]) == ("Greenhouse", None)
        assert found["problem"] == "Greenhouse had a problem on its side (status 500)."
    assert board.call_count == 1


async def test_a_job_that_is_gone(
    mine: Letters, app: FastAPI, ids: dict[Opening, int], board: respx.Route
) -> None:
    before = await look(mine)
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(Job).where(Job.id == ids[PIPELINES]).values(closed_at=datetime.now(UTC))
        )
        await session.execute(update(JobForm).values(read_at=datetime(2026, 1, 1, tzinfo=UTC)))
        await session.commit()
    assert (await look(mine))["form"] == before["form"]
    assert board.call_count == 1


async def test_an_ad_from_somewhere_else(mine: Letters, board: respx.Route) -> None:
    ad = "<p>We sell hats, and we need someone who knows Python and likes hats.</p>" * 8
    job = await mine.done("POST", "/jobs", title="Developer", company="Hattu", html=ad)
    mine.application = (await mine.done("PUT", f"/jobs/{job['id']}/saved"))["id"]
    found = await look(mine)
    assert (found["board"], found["form"], found["url"]) == (None, None, None)
    assert not board.called


async def test_a_form_that_they_paste(mine: Letters, board: respx.Route) -> None:
    form = await paste(mine, f"First Name *\n{PROUD} *\n0/600\n{SALARY}\nCover letter *")
    assert [(each["question"], each["part"], each["max_chars"]) for each in form["fields"]] == [
        (PROUD, "write", 600),
        (SALARY, "you", None),
    ]
    assert form["letter"] == "required"
    assert (await paste(mine, "We sell hats."))["fields"] == []
    # Nothing is kept before they say which questions they want.
    assert (await mine.texts())["answers"] == []
    assert not board.called


async def test_all_the_questions_at_once(mine: Letters) -> None:
    await mine.done(
        "POST", f"/applications/{mine.application}/answers", question=PROUD, max_chars=300
    )
    texts = (await add(mine, WHY, SALARY, PROUD)).json()
    assert [(each["question"], each["max_chars"]) for each in texts["answers"]] == [
        (PROUD, None),
        (WHY, None),
        (SALARY, None),
    ]
    assert texts["answers"][2]["only_you"] == "Only you know what you'd like to earn."
    form = (await look(mine))["form"]
    assert [each["added"] for each in form["fields"]] == [False, True, True, False]


async def test_no_more_than_there_is_room_for(mine: Letters) -> None:
    many = [f"What is {number} times two?" for number in range(MAX_QUESTIONS - 1)]
    assert (await add(mine, *many)).status_code == 200
    assert code(await add(mine, WHY, PROUD)) == (409, "too_many_questions")
    assert len((await mine.texts())["answers"]) == MAX_QUESTIONS - 1
    assert (await add(mine)).status_code == 422


async def test_what_the_form_has_room_for(mine: Letters, board: respx.Route) -> None:
    async def why() -> tuple[str, list[str]]:
        pack = await mine.done("GET", f"/applications/{mine.application}/pack")
        letter = next(part for part in pack["parts"] if part["key"] == "letter")
        return letter["why"], pack["notes"]

    assert (await why())[0] == "There's none for this job yet."
    file = [{"type": "input_file"}]
    questions = [
        *QUESTIONS,
        {"label": "Cover Letter", "required": True, "fields": file},
        {"label": "Portfolio", "required": False, "fields": file},
    ]
    board.respond(json={"questions": questions})
    await look(mine)
    said, notes = await why()
    assert said == "Their form asks for one."
    assert "Their form has a place for other files too: Portfolio." in notes


async def test_a_letter_without_a_place(mine: Letters) -> None:
    letter = await mine.own("Dear team,\n\nI like data.\n\nBest regards,\nMira")
    await mine.done("POST", f"/texts/{letter['id']}/approve")
    await look(mine)
    pack = await mine.done("GET", f"/applications/{mine.application}/pack")
    said = next(part["why"] for part in pack["parts"] if part["key"] == "letter")
    assert said.startswith("Their form has no place for one. In one PDF with your CV")


async def test_nobody_elses_application(
    mine: Letters, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    other = Letters(client, auth(make_token()))
    other.application = mine.application
    path = f"/applications/{mine.application}"
    assert code(await other.ask("GET", f"{path}/form")) == (404, "not_found")
    assert code(await other.ask("POST", f"{path}/form", text="Why us?")) == (404, "not_found")
    assert code(await add(other, WHY)) == (404, "not_found")
