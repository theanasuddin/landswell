"""Finding the job board behind a name or an address, and reading it from then on."""

import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import select

from landswell.api import companies as route
from landswell.core.limits import Limiter
from landswell.db.models import Company
from landswell.db.usage import DAILY_LIMITS
from landswell.jobs import employers
from landswell.jobs.employers import name_of
from landswell.jobs.ingest import ingest_board
from landswell.jobs.refresh import fetch_company
from landswell.sources.base import Board, make_client
from tests.conftest import TokenFactory, auth
from tests.jobs_helpers import add_company, posting
from tests.sources_fixtures import (
    TEAMTAILOR_RSS,
    ashby_job,
    greenhouse_job,
    smart_ad,
    smart_posting,
    workable_job,
)

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

TEXAS = {"name": "Austin, TX"}


class Boards:
    """The job boards out there. Nobody is at home unless a test puts a board up."""

    def __init__(self) -> None:
        self.up: dict[str, dict[str, Any]] = {}
        self.asked: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(str(request.url))
        return httpx.Response(**self.up.get(str(request.url), {"status_code": 404}))

    def greenhouse(self, token: str, *jobs: dict[str, Any], status: int = 200) -> None:
        # Most of them don't say what the employer is called.
        listed = [greenhouse_job(at, company_name=None, **job) for at, job in enumerate(jobs, 1)]
        self.up[f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"] = {
            "status_code": status,
            "json": {"jobs": listed},
        }

    def ashby(self, token: str, *jobs: dict[str, Any]) -> None:
        ids = (f"0a1b2c3d-1111-2222-3333-{at:012}" for at in range(len(jobs)))
        listed = [ashby_job(at, **job) for at, job in zip(ids, jobs, strict=True)]
        url = f"https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=true"
        self.up[url] = {"status_code": 200, "json": {"jobs": listed}}

    def teamtailor(self, host: str, feed: str) -> None:
        self.up[f"https://{host}/jobs.rss"] = {"status_code": 200, "text": feed}

    def workable(self, token: str, *jobs: dict[str, Any]) -> None:
        listed = [workable_job(f"AB{at}", **job) for at, job in enumerate(jobs)]
        url = f"https://apply.workable.com/api/v1/widget/accounts/{token}?details=true"
        self.up[url] = {"status_code": 200, "json": {"name": "Example Oy", "jobs": listed}}

    def smartrecruiters(self, token: str, *jobs: dict[str, Any]) -> None:
        home = f"https://api.smartrecruiters.com/v1/companies/{token}/postings"
        listed = [smart_posting(700_001 + at, **job) for at, job in enumerate(jobs)]
        answer = {"totalFound": len(listed), "content": listed}
        self.up[f"{home}?limit=100&offset=0"] = {"status_code": 200, "json": answer}
        for at, job in enumerate(listed, 700_001):
            self.up[f"{home}/{at}"] = {"status_code": 200, "json": {**smart_ad(at), **job}}

    def ads_opened(self) -> list[str]:
        return [url.rsplit("/", 1)[-1] for url in self.asked if re.search(r"/postings/\d+$", url)]

    def names_tried(self) -> list[str]:
        """On one of the systems, in place of all of them."""
        return [url.split("/")[-1].split("?")[0] for url in self.asked if "ashbyhq" in url]


@pytest.fixture
def boards() -> Iterator[Boards]:
    there = Boards()
    with respx.mock(assert_all_called=False) as router:
        router.route().mock(side_effect=there)
        yield there


class Person:
    def __init__(self, client: httpx.AsyncClient, token: str) -> None:
        self.client = client
        self.headers = auth(token)

    async def ask(self, method: str, path: str, status: int = 200, **more: Any) -> Any:
        answer = await self.client.request(method, path, headers=self.headers, **more)
        assert answer.status_code == status, answer.text
        return answer.json()

    async def look(self, what: str, status: int = 200) -> Any:
        return await self.ask("POST", "/companies/look", status, json={"what": what})

    async def add(self, url: str, status: int = 200) -> Any:
        return await self.ask("POST", "/companies", status, json={"url": url})

    async def left_today(self) -> int:
        shares = (await self.ask("GET", "/me/shares"))["shares"]
        return next(each["left"] for each in shares if each["what"] == "add_employer")


@pytest.fixture
def person(client: httpx.AsyncClient, make_token: TokenFactory) -> Person:
    return Person(client, make_token())


# Looking


async def test_a_name_leads_to_the_board(person: Person, boards: Boards) -> None:
    said = "&lt;p&gt;At Example Labs we build maps. See examplelabs.com.&lt;/p&gt;"
    boards.greenhouse(
        "examplelabs",
        {"content": said},
        # One opening, listed once for each city.
        {"content": said, "location": {"name": "Berlin, Germany"}},
        {"title": "Designer", "content": said, "location": {"name": "Remote, EMEA"}},
        {"title": "Office Manager", "content": said, "location": TEXAS},
        {"title": "Open application", "content": said},
    )

    there = await person.look(" Example  Labs Oy ")

    assert there["known"] == []
    assert there["found"] == [
        {
            "name": "Example Labs",
            "ats": "greenhouse",
            "page": "https://job-boards.greenhouse.io/examplelabs",
            "open_jobs": 2,
            "tech_only": False,
            "examples": [
                {"title": "Senior Data Engineer", "place": "Helsinki, Finland"},
                {"title": "Designer", "place": "Remote, EMEA"},
            ],
        }
    ]
    # With many jobs, they come from all over the board.
    boards.ashby("many", *({"title": f"Job {at}"} for at in range(8)))
    examples = (await person.look("Many"))["found"][0]["examples"]
    assert [each["title"] for each in examples] == ["Job 0", "Job 2", "Job 4"]
    # Nothing is kept from looking.
    assert await person.ask("GET", "/companies") == []


@pytest.mark.parametrize(
    ("what", "first", "then"),
    [
        ("The Example Group Oyj", ["theexamplegroup", "example"], ["theexamplegroupoyj"]),
        ("Example", ["example", "exampleoy"], []),
        ("Ääkköset & Co", ["aakkosetco", "aakkoset"], ["aakkoset-co", "aakkosetcooy"]),
        ("https://careers.example.io/jobs/1?x=2", ["example", "exampleio"], ["exampleoy"]),
        ("www.example-labs.co.uk", ["example-labs", "example-labsuk"], ["examplelabs"]),
    ],
)
async def test_what_a_board_may_be_called(
    person: Person, boards: Boards, what: str, first: list[str], then: list[str]
) -> None:
    assert await person.look(what) == {"known": [], "found": []}
    tried = boards.names_tried()
    assert tried[: len(first)] == first
    assert set(then) <= set(tried[len(first) :])
    # Workable turns away programs that guess a lot, so it's asked for one name only.
    assert len([url for url in boards.asked if "workable" in url]) == 1
    assert len(boards.asked) == 9 * len(tried) + 1

    # The rest is only tried when the likelier ones aren't there.
    boards.ashby(first[-1], {})
    boards.asked.clear()
    assert len((await person.look(what))["found"]) == 1
    assert not set(then) & set(boards.names_tried())


async def test_an_employer_we_read_already(app: FastAPI, person: Person, boards: Boards) -> None:
    async with app.state.sessionmaker() as session:
        siili = await add_company(
            session, "siili", name="Siili Solutions", ats="teamtailor", board_token="siili"
        )
        wolt = await add_company(session, "wolt")
        await ingest_board(session, wolt, [posting("1", title="Senior Data Engineer")])
        await session.commit()

    for what in ("Siili", "siili solutions Oyj", "https://www.siili.com/en", "siili.teamtailor.com",
                 "https://siili.teamtailor.com/jobs/8850757-lead-data-architect"):  # fmt: skip
        there = await person.look(what)
        assert [each["id"] for each in there["known"]] == [siili.id], what
        assert there["found"] == []
    assert there["known"][0]["page"] == "https://siili.teamtailor.com"
    # Nobody had to be asked for that.
    assert boards.asked == []

    # A board under two names shows itself by its jobs.
    boards.greenhouse("woltdelivery", {})
    there = await person.look("Wolt Delivery")
    assert ([each["slug"] for each in there["known"]], there["found"]) == (["wolt"], [])


async def test_a_board_left_behind(person: Person, boards: Boards) -> None:
    boards.greenhouse("example")
    alone = await person.look("Example")
    assert [(each["ats"], each["open_jobs"]) for each in alone["found"]] == [("greenhouse", 0)]
    boards.ashby("example", {}, {"title": "Designer"})
    both = await person.look("Example")
    assert [(each["ats"], each["open_jobs"]) for each in both["found"]] == [("ashby", 2)]


async def test_workable_is_asked_last(person: Person, boards: Boards) -> None:
    boards.workable("m-example", {})
    boards.greenhouse("mexample")
    there = await person.look("M-Example")
    assert [(each["ats"], each["name"]) for each in there["found"]] == [("workable", "Example Oy")]
    assert there["found"][0]["page"] == "https://apply.workable.com/m-example"

    boards.ashby("mexample", {})
    boards.asked.clear()
    assert [each["ats"] for each in (await person.look("M-Example"))["found"]] == ["ashby"]
    assert not [url for url in boards.asked if "workable" in url]


async def test_a_system_that_answers_for_any_name(person: Person, boards: Boards) -> None:
    boards.smartrecruiters("nobody")
    assert await person.look("Nobody") == {"known": [], "found": []}
    nowhere = await person.look("https://careers.smartrecruiters.com/nobody", 422)
    assert nowhere["error"]["message"] == (
        "SmartRecruiters has no open jobs from 'nobody' at the moment."
    )


@pytest.mark.parametrize(
    ("what", "status", "code"),
    [
        ("https://www.linkedin.com/company/example/jobs", 422, "not_an_employer"),
        ("https://job-boards.greenhouse.io", 422, "not_an_employer"),
        ("!?", 422, "not_an_employer"),
        ("https://jobs.lever.co/nobody", 422, "unsupported_link"),
        ("https://job-boards.greenhouse.io/broken", 502, "board_unavailable"),
        ("x", 422, "invalid_input"),
    ],
)
async def test_what_leads_nowhere(
    person: Person, boards: Boards, what: str, status: int, code: str
) -> None:
    boards.greenhouse("broken", status=503)
    assert (await person.look(what, status))["error"]["code"] == code


async def test_so_many_questions_an_hour(
    person: Person, boards: Boards, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(route, "_questions", Limiter(2, 3600))
    boards.ashby("example", {})
    await person.look("Example")
    await person.add("https://jobs.ashbyhq.com/example")
    assert (await person.look("Example", 429))["error"]["code"] == "too_many"
    assert (await person.add("https://jobs.ashbyhq.com/other", 429))["error"]["code"] == "too_many"


# Adding


async def test_adding_an_employer(app: FastAPI, person: Person, boards: Boards) -> None:
    boards.teamtailor("siili.teamtailor.com", TEAMTAILOR_RSS)
    found = (await person.look("siili"))["found"][0]
    assert (found["name"], found["open_jobs"]) == ("Siili Solutions", 2)

    added = await person.add(found["page"])

    assert (added["name"], added["slug"], added["open_jobs"]) == (
        "Siili Solutions", "teamtailor-siili", 2,
    )  # fmt: skip
    assert added["last_success_at"] and added["last_error"] is None
    assert await person.ask("GET", "/companies") == [added]
    jobs = await person.ask("GET", "/jobs", params={"company": added["slug"]})
    assert {each["title"] for each in jobs["items"]} == {
        "Lead Data Architect",
        "Thesis worker, data platforms",
    }
    assert await person.left_today() == DAILY_LIMITS["add_employer"] - 1

    # From here on it's read like the others, and a board that's there can't be added twice.
    async with app.state.sessionmaker() as session:
        company = await session.scalar(select(Company))
        assert company and not company.on_watchlist
        soon = company.next_fetch_at - datetime.now(UTC)
        assert timedelta(hours=3) < soon <= timedelta(hours=4)
    boards.asked.clear()
    assert await person.add(f"{found['page']}/jobs") == added
    assert (boards.asked, await person.left_today()) == ([], DAILY_LIMITS["add_employer"] - 1)


async def test_no_room_for_it(
    app: FastAPI, person: Person, boards: Boards, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with app.state.sessionmaker() as session:
        wolt = await add_company(session, "wolt")
        await ingest_board(session, wolt, [posting("90"), posting("91", title="Designer")])
        await session.commit()
    titles = ("Data Engineer", "Web Developer", "IT Manager")
    boards.ashby("example", *({"title": title} for title in titles))
    board = "https://jobs.ashbyhq.com/example"

    monkeypatch.setattr(employers, "MOST_JOBS", 2)
    problem = (await person.add(board, 409))["error"]
    assert problem["code"] == "too_many_jobs"
    assert "3 open jobs in software, data and AI in Europe" in problem["message"]

    monkeypatch.setattr(employers, "MOST_JOBS", 3)
    monkeypatch.setattr(employers, "ROOM", 4)
    assert (await person.add(board, 409))["error"]["code"] == "no_room"
    # What didn't come of it doesn't count.
    assert await person.left_today() == DAILY_LIMITS["add_employer"]
    assert [each["name"] for each in await person.ask("GET", "/companies")] == ["Wolt"]
    monkeypatch.setattr(employers, "ROOM", 5)
    assert (await person.add(board))["open_jobs"] == 3


async def test_a_very_large_employer(
    app: FastAPI, person: Person, boards: Boards, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only its jobs in software, data and AI come in, and only their ads are opened."""
    monkeypatch.setattr(employers, "MOST_JOBS", 3)
    texas = {"city": "Austin", "country": "us", "fullLocation": "Austin, TX, United States"}
    boards.smartrecruiters(
        "ExampleCranes",
        {"name": "Crane Operator"},
        {"name": "Software Engineer"},
        {"name": "Piping Engineer"},
        {"name": "Data Scientist"},
        {"name": "Cloud Architect", "location": texas},
    )
    page = "https://careers.smartrecruiters.com/ExampleCranes"

    found = (await person.look(page))["found"][0]
    assert (found["name"], found["open_jobs"], found["tech_only"]) == ("Example Cranes", 2, True)
    assert boards.ads_opened() == []
    added = await person.add(page)

    assert (added["open_jobs"], added["tech_only"]) == (2, True)
    assert sorted(boards.ads_opened()) == ["700002", "700004"]
    # A single job of theirs can be added all the same, and it stays while it's on a board.
    link = "https://jobs.smartrecruiters.com/ExampleCranes/700001-crane-operator"
    crane = await person.ask("POST", "/jobs/look", json={"text": link})
    boards.asked.clear()
    await person.ask("PUT", f"/jobs/{crane['job']['id']}/saved", json={})
    async with app.state.sessionmaker() as session, make_client() as client:
        company = await session.scalar(select(Company))
        assert company
        result = await fetch_company(session, client, company.id)
    assert result and (result.seen, result.closed, company.open_jobs) == (3, 0, 3)
    # They were opened a moment ago.
    assert boards.ads_opened() == []


async def test_so_many_employers_a_day(
    person: Person, boards: Boards, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(DAILY_LIMITS, "add_employer", 1)
    boards.ashby("one", {})
    boards.ashby("two", {})
    assert (await person.add("https://www.example.com/jobs", 422))["error"]["code"] == (
        "unsupported_link"
    )
    await person.add("https://jobs.ashbyhq.com/one")
    refused = (await person.add("https://jobs.ashbyhq.com/two", 429))["error"]
    assert refused["code"] == "daily_limit"


async def test_a_job_on_the_employers_own_site(
    app: FastAPI, person: Person, boards: Boards
) -> None:
    async with app.state.sessionmaker() as session:
        wolt = await add_company(session, "wolt")
        address = "https://careers.wolt.com/en/jobs/7?gh_jid=7"
        await ingest_board(session, wolt, [posting("7", url=address)])
        await session.commit()
    link = f"{address}&utm_source=news#apply"
    opened = await person.ask("POST", "/jobs/look", json={"text": link})
    assert opened["job"]["title"] == "Data Engineer" and boards.asked == []


# Names


@pytest.mark.parametrize(
    ("token", "ad", "name"),
    [
        ("n8n", "<p>n8n is a tool. Write to n8n@example.com.</p>", "n8n"),
        ("grafanalabs", "<p>Grafana Labs is remote. www.grafanalabs.com</p>", "Grafana Labs"),
        ("jetbrains", "<p>JetBrains makes tools. At JetBrains, code matters.</p>", "JetBrains"),
        ("supermetricsoy", "<p>Supermetrics moves data.</p>", "Supermetrics"),
        ("aakkoset", "<p>Ääkköset tekee kirjaimia.</p>", "Ääkköset"),
        # Nothing in the ad helps.
        ("example-labs", "<p>We make maps. Read more on example-labs.com.</p>", "Example Labs"),
        ("careers.example.com", "<p>We make maps.</p>", "Careers"),
    ],
)
def test_the_name_as_the_ads_spell_it(token: str, ad: str, name: str) -> None:
    assert name_of(Board("greenhouse", token), [posting(description_html=ad)]) == name


def test_the_name_the_board_gives_goes_first() -> None:
    jobs = [posting(company_name="Example Oy"), posting(company_name="Example Oy"), posting()]
    assert name_of(Board("recruitee", "example"), jobs) == "Example Oy"
