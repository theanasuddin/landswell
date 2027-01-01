"""Open applications: to an employer that hasn't advertised a job."""

import json
import uuid
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select

from landswell.applications import unasked
from landswell.attachments.pages import look_through
from landswell.db.models import Job, Match
from landswell.letters.instructions import for_a_fix, for_a_letter, letter_shape
from landswell.letters.review import review
from landswell.letters.style import NO_AD
from landswell.llm.grounding import Line
from landswell.reading.roles import ROLES
from landswell.voice.voice import Voice
from tests.agent_helpers import FERRIES, PIPELINES, SAUNAS, call, desk_of, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ
from tests.letter_helpers import BUSY, Letters, code, draft, grounds
from tests.tailor_helpers import tailored

MINE = "I built pipelines in Python and Spark."
WHY = "I take their ferry every summer."


class Open(Letters):
    async def begin(
        self, company: str = "Saaristo Lines", role: str = "backend", **more: Any
    ) -> Any:
        response = await self.ask("POST", "/open-applications", company=company, role=role, **more)
        assert response.status_code == 201, response.text
        self.application = response.json()["id"]
        return response.json()

    async def here(self, path: str = "", method: str = "GET", **body: Any) -> Any:
        return await self.done(method, f"/applications/{self.application}{path}", **body)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def models() -> Iterator[respx.Route]:
    with respx.mock:
        respx.post(CLOUDFLARE).mock(return_value=BUSY)
        yield respx.post(GROQ)


@pytest.fixture
async def mine(
    db: None,
    app: FastAPI,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    user_id: uuid.UUID,
    models: respx.Route,
    monkeypatch: pytest.MonkeyPatch,
) -> Open:
    await set_up(app, user_id, PIPELINES, FERRIES, SAUNAS)
    monkeypatch.setattr(unasked, "ENOUGH_JOBS", 2)
    return Open(client, auth(make_token(user_id=user_id)))


def asked_for(page: Any) -> tuple[list[str], list[str]]:
    said = page["unasked"]
    return [each["name"] for each in said["must"]], [each["name"] for each in said["nice"]]


# On the board


@pytest.mark.db
async def test_it_goes_on_the_board_and_nowhere_else(mine: Open, app: FastAPI) -> None:
    before = await mine.done("GET", "/jobs")
    page = await mine.begin(location="Turku")
    assert (page["stage"], page["started"], page["apply_url"]) == ("saved", False, None)
    job = page["job"]
    assert (job["title"], job["company"]["name"]) == ("Backend development", "Saaristo Lines")
    assert (job["location_text"], job["countries"], job["mine"]) == ("Turku", ["FI"], True)
    assert (job["unasked"], job["match"], job["closes_on"]) == (True, None, None)
    # What the two backend jobs ask for, the usual things first.
    said = page["unasked"]
    assert (said["role"], said["title"], said["location"]) == ("backend", None, "Turku")
    assert (said["by"], said["ads"]) == ("others", 2)
    assert asked_for(page) == (["Docker", "Python", "Kubernetes", "SQL"], [])
    assert [each["have"] for each in said["must"]] == [True, True, False, True]

    [item] = (await mine.done("GET", "/applications"))["items"]
    assert item["job"]["unasked"]
    # It's no job that anybody could find.
    after = await mine.done("GET", "/jobs")
    assert after["total"] == before["total"]
    async with app.state.sessionmaker() as session:
        scored = select(func.count()).select_from(Match).where(Match.job_id == job["id"])
        assert await session.scalar(scored) == 0
    # Once more is the same one.
    assert (await mine.begin(company="Saaristo Lines Oy"))["id"] == page["id"]
    assert (await mine.begin(role="analytics"))["id"] != page["id"]


@pytest.mark.db
async def test_their_own_ads_say_most(mine: Open) -> None:
    page = await mine.begin("Borealis", "backend")
    assert (page["unasked"]["by"], page["unasked"]["ads"]) == ("them", 1)
    assert asked_for(page) == (["Docker", "Kubernetes", "Python"], [])
    # They have no ads for this kind of work, and neither has anyone.
    page = await mine.begin("Borealis", "legal")
    assert (page["unasked"]["by"], page["unasked"]["ads"]) == (None, 0)
    assert (page["job"]["title"], asked_for(page)) == ("Legal work", ([], []))


@pytest.mark.db
async def test_changing_and_deleting_it(
    mine: Open, app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    first = await mine.begin()
    other = await mine.begin(role="data_engineering")
    path = f"/open-applications/{first['id']}"
    changed = await mine.done(
        "PUT", path, role="backend", title="Python developer", location="Oulu"
    )
    assert (changed["job"]["title"], changed["unasked"]["title"]) == ("Python developer",) * 2
    assert changed["job"]["location_text"] == "Oulu"
    changed = await mine.done("PUT", path, role="cloud")
    assert (changed["job"]["title"], changed["unasked"]["title"]) == ("Cloud and DevOps", None)
    assert code(await mine.ask("PUT", path, role="data_engineering")) == (409, "there_already")
    assert (await mine.ask("PUT", path, role="astrology")).status_code == 422

    someone_else = Open(client, auth(make_token(user_id=uuid.uuid4())))
    assert code(await someone_else.ask("PUT", path, role="cloud")) == (404, "not_found")
    jobs = (await mine.done("GET", "/jobs"))["items"]
    saved = await mine.done("PUT", f"/jobs/{jobs[0]['id']}/saved")
    no_open_one = await mine.ask("PUT", f"/open-applications/{saved['id']}", role="cloud")
    assert code(no_open_one) == (404, "not_found")

    # The job was only there for it.
    assert (await mine.ask("DELETE", f"/applications/{other['id']}")).status_code == 204
    async with app.state.sessionmaker() as session:
        assert await session.get(Job, other["job"]["id"]) is None
        assert await session.get(Job, first["job"]["id"]) is not None
    await mine.ask("DELETE", f"/applications/{saved['id']}")
    async with app.state.sessionmaker() as session:
        assert await session.get(Job, jobs[0]["id"]) is not None


@pytest.mark.db
async def test_their_kinds_of_work_come_first(mine: Open) -> None:
    kinds = (await mine.done("GET", "/open-applications/kinds"))["kinds"]
    assert {each["value"] for each in kinds} == set(ROLES) == set(unasked.WORK)
    assert kinds[0] == {"value": "data_engineering", "label": "Data engineering"}


# What goes out


@pytest.mark.db
async def test_the_letter(mine: Open, models: respx.Route) -> None:
    await mine.begin()
    texts = await mine.texts()
    assert texts["suits"] == {"tone": "plain", "why": "It suits most employers."}
    assert texts["worth_saying"][0].endswith("and not someone else who does this work?")
    assert not any(" ad " in question for question in texts["worth_saying"])
    models.mock(return_value=draft(["I'd like to do backend work for you.", MINE]))
    letter = await mine.write(own_words=WHY)
    assert letter["steps"][0]["title"] == "Read what's known about them and your profile"
    assert "jobs like this ask for" in letter["steps"][1]["found"]
    [system, sources] = json.loads(models.calls[0].request.content)["messages"]
    assert "Nobody has advertised a job" in system["content"]
    about = sources["content"].split("PROFILE")[0]
    assert about.strip() == "OPEN APPLICATION\n1. Backend development at Saaristo Lines"
    assert WHY.removesuffix(".") in sources["content"]
    assert letter["around"]["usual_subject"] == "Open application: Backend development"

    await mine.own(f"Dear Saaristo Lines,\n\n{MINE} I'm applying for the position.\n\nBest\nTest")
    there = await mine.now()
    assert [each for line in there["lines"] for each in _habits(line)] == [str(NO_AD)]
    done = await mine.done("POST", f"/texts/{there['id']}/approve", anyway=True)
    assert done["status"] == "approved"
    file = await mine.ask("GET", f"/texts/{there['id']}/file/pdf")
    if file.status_code == 200:
        assert "Open-Application" in file.headers["content-disposition"]


def _habits(line: Any) -> list[Any]:
    return [habit for sentence in line["sentences"] for habit in sentence["habits"]]


@pytest.mark.db
async def test_what_goes_along(mine: Open) -> None:
    await mine.begin()
    await mine.own(f"Dear Saaristo Lines,\n\n{MINE}\n\nBest\nTest")
    pack = await mine.here("/pack")
    assert (pack["asked"], pack["missing"]) == ([], [])
    letter, cv = (
        next(part for part in pack["parts"] if part["key"] == key) for key in ("letter", "cv")
    )
    assert letter["label"] == "Open application"
    assert cv["why"] == "Your profile, with what jobs like this ask for on top."
    there = await mine.now()
    await mine.done("POST", f"/texts/{there['id']}/approve", anyway=True)
    pack = await mine.here("/pack")
    letter = next(part for part in pack["parts"] if part["key"] == "letter")
    assert letter["name"] == "Test-Person-Open-Application-Saaristo-Lines.pdf"
    assert letter["why"].startswith("It says why you write to them")
    pdf = await mine.ask("GET", f"/applications/{mine.application}/pack/pdf")
    assert "Open application: Backend development" in look_through(pdf.content).text


@pytest.mark.db
async def test_the_email_that_carries_it(mine: Open) -> None:
    await mine.begin()
    offered = (await mine.here("/contacts"))["offers"]
    assert offered[0]["purpose"] == "application"
    assert offered[0]["why"].startswith("Nobody has advertised this")
    path = f"/applications/{mine.application}/emails"
    email = (await mine.ask("POST", path, purpose="application", said=WHY)).json()
    assert email["email"]["subject"] == "Open application: Backend development, Test Person"
    first, said, last = email["body"].split("\n\n")[1:-1]
    assert first == (
        "I'd like to work at Saaristo Lines, and this is an open application (Backend "
        "development). My CV is attached."
    )
    assert (said, last) == (WHY, "Could we talk for a quarter of an hour?")
    await mine.here(method="PATCH", stage="applied")
    later = (await mine.ask("POST", path, purpose="follow_up")).json()
    assert later["email"]["subject"] == "My open application (Backend development)"
    assert "I sent you an open application (Backend development) today" in later["body"]
    assert "note" not in [each["purpose"] for each in (await mine.here("/contacts"))["offers"]]
    for purpose in ("feedback", "withdraw"):
        text = (await mine.ask("POST", path, purpose=purpose)).json()["body"]
        assert "my open application (Backend development)" in text


@pytest.mark.db
async def test_the_cv_goes_by_what_such_jobs_ask_for(mine: Open, models: respx.Route) -> None:
    await mine.begin()
    models.mock(return_value=tailored("", [], {}))
    states = await mine.states(f"/applications/{mine.application}/cv")
    steps = states[-1]["steps"]
    assert steps[0]["title"] == "Read what jobs like this ask for and your CV"
    assert steps[0]["found"].split(". ")[1].startswith("Jobs like this often ask for 4 skills")
    whys = [change["why"] or "" for change in states[-1]["changes"]]
    assert whys and not any(" ad " in why for why in whys)
    assert all(change["ad"] == [] for change in states[-1]["changes"])


@pytest.mark.db
async def test_getting_ready_for_a_talk(mine: Open, models: respx.Route) -> None:
    await mine.begin(location="Oulu")
    models.mock(return_value=BUSY)
    made = await mine.ask(
        "POST",
        f"/applications/{mine.application}/interviews",
        name="First call",
        kind="video",
        on="2027-03-01",
    )
    assert made.status_code in (200, 201), made.text
    page = await mine.done("POST", f"/applications/{mine.application}/preparation")
    said = json.dumps(page)
    assert "Nobody has told you yet why they're looking." in said
    assert "Jobs like this ask for Kubernetes, and your profile doesn't show it." in said
    assert "the ad" not in said.lower()


@pytest.mark.db
async def test_the_agent_knows_that_there_is_no_ad(
    mine: Open, app: FastAPI, user_id: uuid.UUID
) -> None:
    page = await mine.begin()
    desk = await desk_of(app, user_id)
    board = await call(desk, "list_applications")
    assert "Backend development" in board
    told = await call(desk, "read_jobs", ids=[page["job"]["id"]])
    assert "the employer hasn't advertised a job" in told
    assert "Jobs like it ask for: Docker, Python, SQL, Kubernetes." in told


# The words


def test_a_model_is_never_told_of_an_ad() -> None:
    for opens in ("them", "work", "reason"):
        for length in ("short", "usual", "page"):
            shape = letter_shape(
                opens=opens, length=length, gap=True, may_confess=False, unasked=True
            )
            letter = for_a_letter(opens=opens, unasked=True).replace("{shape}", shape)
            assert "{" not in letter
            assert "job ad" not in letter and "in the ad" not in letter and "ASKED" not in letter
            assert "Nobody has advertised a job" in letter
    assert "job ad" not in for_a_fix(Voice(), unasked=True)


@pytest.mark.parametrize(
    ("sentence", "wrong"),
    [
        ("I read your ad on Monday.", True),
        ("I'm applying for this role at your company.", True),
        ("The position fits what I do.", True),
        ("I saw the job you advertised.", True),
        ("I put the sensors in position.", False),
        ("I'd like to work on your pipelines.", False),
    ],
)
def test_it_speaks_of_no_ad(sentence: str, wrong: bool) -> None:
    both = grounds()
    both = type(both)(**{**both.__dict__, "unasked": True, "wanted": both.ad, "ad": both.ad[:1]})
    [found] = review(sentence, both).sentences
    assert (NO_AD in found.habits) is wrong
    [found] = review(sentence, grounds()).sentences
    assert NO_AD not in found.habits


def test_what_such_jobs_ask_for_proves_nothing_about_them() -> None:
    both = grounds()
    about = (Line("Data engineering at Tulva Payments Oy in Espoo, Finland"),)
    there = type(both)(
        **{**both.__dict__, "unasked": True, "wanted": both.ad, "ad": about, "whole_ad": about}
    )
    claim = "Your team builds streaming pipelines with Kafka."
    assert review(claim, both).sentences[0].doubts == ()
    [doubt] = review(claim, there).sentences[0].doubts
    assert doubt.startswith("Nothing we know of mentions")
