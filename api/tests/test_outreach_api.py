"""Emails to employers in the API: the plain one, a model's, who it goes to, and what follows once
it's sent."""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, update

from landswell.core.workdays import workday
from landswell.db.models import ApplicationText, EmployerPerson, Job, JobRequirements, Profile
from landswell.outreach.people import MOST_PEOPLE
from landswell.outreach.store import MOST_EMAILS
from tests.agent_helpers import PIPELINES, Opening, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ
from tests.letter_helpers import BUSY, Letters, code, draft, sentence

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

NEEA = {"name": "Neea Turunen", "role": "team lead", "email": "neea@acme.example", "phone": None}
PETRA = {"name": "Petra Salo", "email": "petra@acme.example"}
ASKS = "Is the job open to people who start in March?"
TODAY = datetime.now(UTC).date()


@pytest.fixture(autouse=True)
def models() -> Iterator[respx.Route]:
    with respx.mock:
        respx.post(CLOUDFLARE).mock(return_value=BUSY)
        yield respx.post(GROQ)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id, PIPELINES)


@pytest.fixture
async def mine(
    client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID, ids: dict[Opening, int]
) -> Letters:
    mine = Letters(client, auth(make_token(user_id=user_id)))
    mine.application = (await mine.done("PUT", f"/jobs/{ids[PIPELINES]}/saved"))["id"]
    return mine


@pytest.fixture
async def an_ad_with_neea(app: FastAPI, ids: dict[Opening, int]) -> None:
    async with app.state.sessionmaker() as session:
        needs = update(JobRequirements).where(JobRequirements.job_id == ids[PIPELINES])
        await session.execute(needs.values(contacts=[NEEA]))
        sends = "<p>Send your application to jobs@acme.example.</p>"
        await session.execute(
            update(Job).where(Job.id == ids[PIPELINES]).values(
                description_html=Job.description_html + sends
            )
        )  # fmt: skip
        await session.commit()


async def begin(mine: Letters, purpose: str = "question", **more: Any) -> Any:
    said = {"said": ASKS} if purpose in ("question", "other") else {}
    path = f"/applications/{mine.application}/emails"
    return await mine.done("POST", path, **{"purpose": purpose} | said | more)


async def contacts(mine: Letters) -> Any:
    return await mine.done("GET", f"/applications/{mine.application}/contacts")


async def application(mine: Letters) -> Any:
    return await mine.done("GET", f"/applications/{mine.application}")


async def move(mine: Letters, **change: Any) -> Any:
    return await mine.done("PATCH", f"/applications/{mine.application}", **change)


async def test_a_plain_email_is_there_at_once(mine: Letters, models: respx.Route) -> None:
    email = await begin(mine, to=NEEA)
    assert email["kind"] == "email"
    assert email["email"] == {
        "purpose": "question", "subject": "A question about the Data Engineer job", "to": NEEA,
        "for_a_model": True, "sent_at": None,
    }  # fmt: skip
    hello, first, asks, last, bye = email["body"].split("\n\n")
    assert hello == "Dear Neea Turunen,"
    assert first.startswith("I'd like to apply for the Data Engineer job, and one thing")
    assert (asks, last) == (ASKS, "A short answer is enough.")
    assert bye.splitlines()[1] == "Test Person"
    assert (email["in_doubt"], email["could_be_plainer"], email["status"]) == (0, 0, "draft")
    assert (email["made_by"], email["own_words"]) == (None, ASKS)
    there = await mine.texts()
    assert [each["id"] for each in there["emails"]] == [email["id"]]
    assert (there["letter"], there["answers"]) == (None, [])
    assert there["emails_left"] == there["emails_a_day"] == 12
    # It costs no model, and the job can't be taken off the list without a question any more.
    assert not models.called
    assert (await application(mine))["started"]


async def test_it_says_nothing_until_they_have(mine: Letters) -> None:
    path = f"/applications/{mine.application}/emails"
    for purpose in ("question", "other"):
        nothing = await mine.ask("POST", path, purpose=purpose, said=" ")
        assert code(nothing) == (422, "nothing_to_say")
    assert code(await mine.ask("POST", path, purpose="poem"))[0] == 422
    bad = await mine.ask("POST", path, purpose="note", to={"email": "neea"})
    assert bad.status_code == 422


async def test_a_model_makes_more_of_it(
    mine: Letters, app: FastAPI, models: respx.Route, user_id: uuid.UUID
) -> None:
    async with app.state.sessionmaker() as session:
        await session.execute(update(Profile).values(phone="+358 40 999 8888"))
        await session.commit()
    plain = await begin(mine, to=NEEA)
    better = draft(
        ["I'd like to apply for the data engineer job, and I have one question first.", ASKS],
        ["At Some Company I built pipelines in Python and Spark."],
    )
    models.mock(return_value=better)
    states = await mine.states(f"/texts/{plain['id']}/draft", own_words=ASKS, tone="plain")
    last = states[-1]
    assert states[0]["status"] == "writing" and states[0]["body"] == plain["body"]
    assert last["body"].startswith(
        "Dear Neea Turunen,\n\nI'd like to apply for the data engineer job"
    )
    assert last["body"].endswith("Test Person\n+358 40 999 8888")
    assert (last["in_doubt"], last["could_be_plainer"]) == (0, 0)
    assert [step["title"] for step in last["steps"]] == [
        "Read the ad and your profile", "Wrote the email", "Checked 3 sentences",
    ]  # fmt: skip
    said = json.loads(models.calls.last.request.content)["messages"][1]["content"]
    assert said.startswith("SO FAR\nThey haven't applied for the Data Engineer job at Acme yet.")
    # Whom they write to is nobody's business but their own.
    everything = models.calls.last.request.content.decode()
    assert not any(each in everything for each in ("Neea", "Turunen", "acme.example", "999 8888"))
    # What was there before can come back.
    assert (await mine.done("POST", f"/texts/{plain['id']}/previous"))["body"] == plain["body"]
    assert (await mine.texts())["emails_left"] == 11


async def test_when_every_model_is_busy_the_plain_one_stays(
    mine: Letters, models: respx.Route
) -> None:
    plain = await begin(mine)
    models.mock(return_value=BUSY)
    last = (await mine.states(f"/texts/{plain['id']}/draft", own_words=ASKS))[-1]
    assert (last["body"], last["problem"]) == (plain["body"], "models_busy")
    assert (await mine.texts())["emails_left"] == 12


async def test_no_model_for_a_day_and_a_time(mine: Letters) -> None:
    email = await begin(mine, "withdraw")
    assert email["email"]["for_a_model"] is False
    no = await mine.ask("POST", f"/texts/{email['id']}/draft", tone="plain")
    assert code(no) == (404, "not_found")


async def test_the_greeting_goes_with_the_person(mine: Letters) -> None:
    email = await begin(mine, to=NEEA)
    path = f"/texts/{email['id']}/email"
    other = await mine.done("PUT", path, to=PETRA, subject="  A question \n first ")
    assert other["body"].startswith("Dear Petra Salo,")
    assert other["body"].split("\n\n")[1:] == email["body"].split("\n\n")[1:]
    assert other["email"]["subject"] == "A question first"
    nobody = await mine.done("PUT", path, to=None, subject="A question")
    assert nobody["email"]["to"] is None
    assert nobody["body"].split("\n\n")[0].endswith("Acme team,")
    assert nobody["in_doubt"] == 0
    # A greeting of their own stays.
    own = nobody["body"].replace(nobody["body"].split("\n\n")[0], "Good morning,")
    await mine.done("PUT", f"/texts/{email['id']}", body=own)
    again = await mine.done("PUT", path, to=NEEA, subject="A question")
    assert again["body"].startswith("Good morning,")
    assert (await mine.ask("PUT", path, to=NEEA, subject=" ")).status_code == 422


async def test_sending_it_goes_into_the_history(mine: Letters, app: FastAPI) -> None:
    email = await begin(mine, to=NEEA)
    sent = await mine.done("POST", f"/texts/{email['id']}/sent")
    assert sent["email"]["sent_at"]
    now = await application(mine)
    assert (now["events"][0]["kind"], now["events"][0]["text"]) == (
        "email", "Asked Neea Turunen about the job",
    )  # fmt: skip
    look = workday(TODAY + timedelta(days=3)).isoformat()
    assert now["next"] == {"text": "See if Neea Turunen has answered", "on": look}
    assert now["stage"] == "saved"
    # It stays the way it went out.
    for method, path, body in (
        ("PUT", "", {"body": "Hi"}),
        ("PUT", "/email", {"to": None, "subject": "Hi"}),
        ("POST", "/draft", {"tone": "plain"}),
        ("POST", "/sentences", {"sentence": ASKS, "decision": "remove"}),
    ):
        no = await mine.ask(method, f"/texts/{email['id']}{path}", **body)
        assert code(no) == (409, "already_sent"), path
    # Saying it twice changes nothing.
    await mine.done("POST", f"/texts/{email['id']}/sent")
    assert len((await application(mine))["events"]) == 2
    async with app.state.sessionmaker() as session:
        [kept] = (await session.scalars(select(EmployerPerson))).all()
    assert (kept.name, kept.email, kept.employer_key) == (NEEA["name"], NEEA["email"], "acme")


async def test_it_was_not_sent_after_all(mine: Letters) -> None:
    email = await begin(mine, to=NEEA)
    assert code(await mine.ask("DELETE", f"/texts/{email['id']}/sent")) == (409, "not_sent")
    await mine.done("POST", f"/texts/{email['id']}/sent")
    back = await mine.done("DELETE", f"/texts/{email['id']}/sent")
    assert back["email"]["sent_at"] is None
    now = await application(mine)
    assert (now["next"], [event["kind"] for event in now["events"]]) == (None, ["stage"])
    await mine.done("PUT", f"/texts/{email['id']}", body="Hello,\n\nIs it remote?\n\nBest,\nTest")


async def test_an_application_by_email_is_an_application(mine: Letters) -> None:
    email = await begin(mine, "application", to={"email": "jobs@acme.example"})
    assert "My CV is attached." in email["body"]
    assert email["email"]["to"]["name"] is None
    await mine.done("POST", f"/texts/{email['id']}/sent")
    now = await application(mine)
    assert (now["stage"], now["applied_on"]) == ("applied", TODAY.isoformat())
    assert now["next"]["text"] == "See if Acme has answered"
    assert [event["kind"] for event in now["events"]] == ["stage", "email", "stage"]
    await mine.done("DELETE", f"/texts/{email['id']}/sent")
    now = await application(mine)
    assert (now["stage"], now["next"], len(now["events"])) == ("saved", None, 1)


async def test_taking_an_application_back(mine: Letters) -> None:
    await move(mine, stage="applied")
    email = await begin(mine, "withdraw")
    await mine.done("POST", f"/texts/{email['id']}/sent")
    now = await application(mine)
    assert (now["stage"], now["outcome"], now["next"]) == ("closed", "withdrawn", None)
    await mine.done("DELETE", f"/texts/{email['id']}/sent")
    assert (await application(mine))["stage"] == "applied"


async def test_a_plan_of_their_own_stays(mine: Letters) -> None:
    own = {"text": "Call the recruiter", "on": (TODAY + timedelta(days=2)).isoformat()}
    await move(mine, next=own)
    email = await begin(mine, to=NEEA)
    await mine.done("POST", f"/texts/{email['id']}/sent")
    assert (await application(mine))["next"] == own


async def test_a_sentence_in_doubt_comes_first(mine: Letters) -> None:
    email = await begin(mine)
    wrong = "I led nine people at Some Company."
    body = email["body"].replace("A short answer is enough.", wrong)
    email = await mine.done("PUT", f"/texts/{email['id']}", body=body)
    assert email["in_doubt"] == 1
    assert code(await mine.ask("POST", f"/texts/{email['id']}/sent")) == (409, "in_doubt")
    assert sentence(await mine.decide(email, wrong, "vouch"), wrong)["vouched"]
    await mine.done("POST", f"/texts/{email['id']}/sent")
    # There's nothing to approve about an email.
    other = await begin(mine)
    assert code(await mine.ask("POST", f"/texts/{other['id']}/approve")) == (404, "not_found")


async def test_who_there_is_to_write_to(mine: Letters, an_ad_with_neea: None) -> None:
    found = await contacts(mine)
    assert [(each["name"], each["email"], each["source"]) for each in found["people"]] == [
        ("Neea Turunen", "neea@acme.example", "ad"), (None, "jobs@acme.example", "ad"),
    ]  # fmt: skip
    assert [each["takes_applications"] for each in found["people"]] == [False, True]
    question, by_email, other = found["offers"]
    assert question["why"] == "The ad names Neea Turunen for questions."
    assert by_email["why"] == "The ad wants applications sent to jobs@acme.example."
    assert (by_email["to"]["email"], other["why"]) == ("jobs@acme.example", None)
    assert found["questions"] and all(each.endswith("?") for each in found["questions"])

    await move(mine, stage="applied")
    first = (await contacts(mine))["offers"][0]
    assert (first["purpose"], first["to"]) == ("note", NEEA)
    assert first["why"] == "You applied today, and the ad names Neea Turunen."
    email = await begin(mine, "note", to=NEEA)
    await mine.done("POST", f"/texts/{email['id']}/sent")
    found = await contacts(mine)
    assert all(each["why"] is None for each in found["offers"])
    assert found["people"][0]["source"] == "own" and found["people"][0]["wrote_at"]
    assert found["people"][0]["is_in_the_ad"]


async def test_people_at_an_employer(
    mine: Letters, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    path = "/employers/acme/people"
    assert await mine.done("GET", path) == []
    nobody = await mine.ask("POST", path, role="recruiter")
    assert nobody.status_code == 422
    [petra] = await mine.done("POST", path, **PETRA, note="Met at a fair in Tampere.")
    assert (petra["name"], petra["note"], petra["source"]) == (
        "Petra Salo", "Met at a fair in Tampere.", "own",
    )  # fmt: skip
    # The same one again only adds what's new.
    [petra] = await mine.done("POST", path, name="petra salo", phone="+358 40 123 4567")
    assert petra["email"] == PETRA["email"] and petra["phone"] == "+358 40 123 4567"
    assert petra["note"] == "Met at a fair in Tampere."
    assert (await contacts(mine))["people"][0]["id"] == petra["id"]

    its = f"{path}/{petra['id']}"
    [changed] = await mine.done("PUT", its, name="Petra Salo", role="CTO")
    assert (changed["role"], changed["email"]) == ("CTO", None)
    stranger = Letters(client, auth(make_token(user_id=uuid.uuid4())))
    for method in ("PUT", "DELETE"):
        no = await stranger.ask(method, its, **({"name": "X"} if method == "PUT" else {}))
        assert no.status_code == 404
    assert await stranger.done("GET", path) == []
    assert await mine.done("DELETE", its) == []
    assert code(await mine.ask("DELETE", its)) == (404, "not_found")

    for number in range(MOST_PEOPLE):
        await mine.done("POST", path, name=f"Person {number}")
    assert code(await mine.ask("POST", path, name="One More")) == (409, "too_many_people")


async def test_nobody_else_sees_an_email(
    mine: Letters, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    email = await begin(mine, to=NEEA)
    stranger = Letters(client, auth(make_token(user_id=uuid.uuid4())))
    for method, path, body in (
        ("GET", f"/applications/{mine.application}/contacts", {}),
        ("POST", f"/applications/{mine.application}/emails", {"purpose": "note"}),
        ("PUT", f"/texts/{email['id']}/email", {"subject": "Hi"}),
        ("POST", f"/texts/{email['id']}/sent", {}),
        ("DELETE", f"/texts/{email['id']}/sent", {}),
    ):
        assert code(await stranger.ask(method, path, **body)) == (404, "not_found"), path


async def test_an_email_can_go_again(mine: Letters, app: FastAPI) -> None:
    email = await begin(mine)
    await mine.done("POST", f"/texts/{email['id']}/sent")
    assert (await mine.ask("DELETE", f"/texts/{email['id']}")).status_code == 204
    async with app.state.sessionmaker() as session:
        assert not await session.scalar(select(func.count()).select_from(ApplicationText))
    for _ in range(MOST_EMAILS):
        await begin(mine, "follow_up")
    full = await mine.ask("POST", f"/applications/{mine.application}/emails", purpose="follow_up")
    assert code(full) == (409, "too_many_emails")


async def test_around_an_interview(mine: Letters) -> None:
    day: date = workday(TODAY + timedelta(days=3))
    path = f"/applications/{mine.application}/interviews"
    made = await mine.ask(
        "POST", path, name="First talk", on=day.isoformat(), at="13:00", kind="video",
        people=["Petra Salo, team lead"],
    )  # fmt: skip
    assert made.status_code == 201
    first = (await contacts(mine))["offers"][0]
    assert (first["purpose"], first["to"]["name"]) == ("invitation", "Petra Salo")
    yes = await begin(mine, "invitation", to=first["to"])
    assert f"{day:%A} {day.day} {day:%B} at 13:00 works for me" in yes["body"]
    no = await begin(mine, "invitation", agrees=False, said="on Friday after 12")
    assert "I could make it on Friday after 12. Would that suit you?" in no["body"]
    assert (await contacts(mine))["offers"][0]["why"] is None
