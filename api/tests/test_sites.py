"""Job sites, where many employers advertise."""

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import THE_AD, Company, Job, JobPosting
from landswell.jobs.cleanup import close_unread_jobs
from landswell.jobs.ingest import Changes, ingest_board
from landswell.jobs.sites import read_site
from landswell.sources import himalayas, platsbanken
from landswell.sources.base import SourceError, make_client
from landswell.sources.locations import EUROPE, country_name
from tests.conftest import auth
from tests.jobs_helpers import add_company, posting
from tests.sources_fixtures import himalayas_job, platsbanken_ad

NOW = datetime(2027, 1, 2, 9, 0, tzinfo=UTC)
IN_SWEDISH = (
    "<p>Vi söker dig som vill bygga våra dataflöden och arbeta tillsammans med oss i Göteborg. Du "
    "har erfarenhet av Python och SQL, och du trivs med att ta ansvar för det du gör.</p>"
)
AD = platsbanken_ad()["description"]["text_formatted"]


def taken_down(number: int) -> dict[str, Any]:
    return {"id": number, "removed": True, "removed_date": "2027-01-02T08:00:00"}


# One ad


def test_an_ad_becomes_a_job() -> None:
    job = platsbanken.normalize(platsbanken_ad())
    assert job is not None
    assert (job.external_id, job.title) == ("30000001", "Data Engineer")
    assert job.company_name == "Skärgårdens Automater"
    assert job.url == "https://arbetsformedlingen.se/platsbanken/annonser/30000001"
    assert job.apply_url == job.url
    assert (job.locations, job.country_codes) == (["Göteborg, Sweden"], ["SE"])
    assert (job.work_mode, job.employment_type) == ("hybrid", "full_time")
    assert job.published_at == datetime(2026, 12, 30, 7, 15, tzinfo=UTC)
    assert job.closes_on == date(2027, 1, 31)
    assert job.ends_at == datetime(2027, 1, 31, 22, 59, 59, tzinfo=UTC)
    assert "front.desk" not in str(job)


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        ("Skärgårdens Automater Aktiebolag", "Skärgårdens Automater"),
        ("Skärgårdens Automater AB (publ)", "Skärgårdens Automater"),
        ("AB Fyrljus", "AB Fyrljus"),
    ],
)
def test_names_come_without_the_kind_of_company(said: str, expected: str) -> None:
    job = platsbanken.normalize(platsbanken_ad(employer={"name": said}))
    assert job is not None and job.company_name == expected


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"workplace_model": {"label": "Arbete på plats"}}, ("onsite", "full_time")),
        ({"workplace_model": {"label": "Distansarbete"}}, ("remote", "full_time")),
        ({"workplace_model": {"label": None}}, (None, "full_time")),
        ({"workplace_model": None, "working_hours_type": {"label": "Deltid"}}, (None, "part_time")),
        ({"employment_type": {"label": "Tidsbegränsad anställning"}}, ("hybrid", "contract")),
        ({"headline": "Data Engineering Intern"}, ("hybrid", "internship")),
    ],
)
def test_kinds_of_work(overrides: dict[str, Any], expected: tuple[str | None, str]) -> None:
    job = platsbanken.normalize(platsbanken_ad(**overrides))
    assert job is not None
    assert (job.work_mode, job.employment_type) == expected


def test_what_stands_beside_the_ad_goes_into_it() -> None:
    job = platsbanken.normalize(
        platsbanken_ad(
            application_details={"email": "jobs@example.com", "reference": "2027/<14>"},
            application_contacts=[
                {"name": "Majken Boj", "email": "majken@example.com", "telephone": None},
                {"name": None, "description": "Union", "email": None, "telephone": "08-000"},
            ],
        )
    )
    assert job is not None
    assert job.description_html.endswith(
        "<h3>How to apply</h3><p>Apply by email: jobs@example.com</p>"
        "<p>Give this reference: 2027/&lt;14&gt;</p>"
        "<p>Contact person: Majken Boj, majken@example.com</p>"
    )


def test_an_ad_without_formatting_or_a_town() -> None:
    job = platsbanken.normalize(
        platsbanken_ad(
            description={"text": "You build <pipelines>.\nIn Python.\n\nApply today."},
            workplace_address={"country": "Norge"},
        )
    )
    assert job is not None
    assert job.description_html == (
        "<p>You build &lt;pipelines&gt;.<br>In Python.</p><p>Apply today.</p>"
    )
    assert (job.locations, job.country_codes) == (["Norway"], ["NO"])


def test_a_remote_job() -> None:
    job = himalayas.normalize(himalayas_job())
    assert job is not None
    assert (job.external_id, job.company_name) == ("fyrljus/data-engineer", "Fyrljus")
    assert job.url == "https://himalayas.app/companies/fyrljus/jobs/data-engineer"
    # Their terms: the link for applying stays as it is.
    assert job.apply_url == f"{job.url}?utm_source=api"
    assert (job.locations, job.country_codes) == (["Worldwide"], [])
    assert (job.work_mode, job.employment_type) == ("remote", "full_time")
    assert job.published_at == datetime(2026, 12, 31, 5, 48, 8, tzinfo=UTC)
    assert job.ends_at == datetime(2027, 3, 1, 5, 48, 8, tzinfo=UTC)
    assert job.closes_on is None
    assert job.salary == {
        "low": 81000.0, "high": 94000.0, "currency": "EUR", "per": "year", "text": "",
    }  # fmt: skip


@pytest.mark.parametrize(
    ("countries", "expected"),
    [
        (["Brazil", "Sweden", "Finland"], (["Finland", "Sweden"], ["FI", "SE"])),
        ([country_name(code) for code in EUROPE], (["Europe"], [])),
        (["Brazil", "Canada"], (["Brazil", "Canada"], ["BR", "CA"])),
    ],
)
def test_where_a_remote_job_is_open(
    countries: list[str], expected: tuple[list[str], list[str]]
) -> None:
    job = himalayas.normalize(himalayas_job(locationRestrictions=countries))
    assert job is not None and (job.locations, job.country_codes) == expected


@pytest.mark.parametrize(
    "pay",
    [
        {"minSalary": None, "maxSalary": None, "currency": None},
        {"salaryPeriod": "weekly"},
        {"minSalary": 0, "maxSalary": 0},
    ],
)
def test_pay_that_says_nothing(pay: dict[str, Any]) -> None:
    job = himalayas.normalize(himalayas_job(**pay))
    assert job is not None and job.salary is None


# Reading it


class Remote:
    """Himalayas, with the jobs that each title brings up."""

    def __init__(self) -> None:
        self.jobs: dict[str, list[dict[str, Any]]] = {}
        self.closed: set[str] = set()
        self.pages: list[tuple[str, int]] = []
        self.looked_at: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path != "/jobs/api/search":
            which = request.url.path.rpartition("/")[2]
            self.looked_at.append(which)
            return httpx.Response(410 if which in self.closed else 200, json={})
        sent = dict(request.url.params)
        assert (sent["country"], sent["sort"]) == ("FI", "recent")
        self.pages.append((sent["q"], page := int(sent["page"])))
        return httpx.Response(
            200, json={"jobs": self.jobs.get(sent["q"], [])[(page - 1) * 2 :][:2]}
        )


class Stream:
    """Platsbanken's stream, with the ads that it has."""

    def __init__(self) -> None:
        self.ads: list[dict[str, Any]] = []
        self.asked: list[tuple[str, str]] = []
        self.status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        sent = parse_qs(urlsplit(str(request.url)).query)
        assert sent["occupation-concept-id"] == ["apaJ_2ja_LuF"]
        self.asked.append((sent["date"][0], sent["updated-before-date"][0]))
        return httpx.Response(self.status, json=self.ads)


@pytest.fixture
def stream() -> Any:
    with respx.mock(assert_all_called=False) as net:
        there = Stream()
        net.get(host="jobstream.api.jobtechdev.se").mock(side_effect=there)
        yield there


@pytest.fixture
def remote() -> Any:
    with respx.mock(assert_all_called=False) as net:
        there = Remote()
        net.get(host="himalayas.app").mock(side_effect=there)
        yield there


@pytest.fixture
async def session(app: FastAPI, db: None) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


@pytest.fixture
async def site(session: AsyncSession) -> Company:
    return await add_company(
        session, "platsbanken", name="Platsbanken", ats="platsbanken", board_token="data-it"
    )


async def read(session: AsyncSession, site: Company, now: datetime = NOW) -> Any:
    async with make_client() as client:
        result = await read_site(session, client, site, now)
    await session.commit()
    return result


async def jobs_now(session: AsyncSession) -> list[Job]:
    open_now = select(Job).options(*THE_AD).where(Job.closed_at.is_(None)).order_by(Job.id)
    return list(await session.scalars(open_now.execution_options(populate_existing=True)))


@pytest.mark.db
async def test_the_first_readings_catch_up_a_few_days_at_a_time(
    session: AsyncSession, site: Company, stream: Stream
) -> None:
    now = NOW
    await read(session, site, now)
    while site.next_fetch_at > now:
        now = site.next_fetch_at
        await read(session, site, now)
    assert site.read_to == now
    assert stream.asked[0] == ("2026-11-03T10:00:00", "2026-11-08T10:00:00")
    assert stream.asked[1] == ("2026-11-08T07:00:00", "2026-11-13T10:00:00")
    assert len(stream.asked) == 13
    later = now + timedelta(hours=4)
    await read(session, site, later)
    assert site.read_to == later
    assert len(stream.asked) == 14


@pytest.mark.db
async def test_ads_in_english_come_in_and_go(
    session: AsyncSession, site: Company, stream: Stream
) -> None:
    site.read_to = NOW - timedelta(hours=4)
    stream.ads = [
        platsbanken_ad(1),
        platsbanken_ad(2, headline="Backend Developer", employer={"name": "Fyrljus AB"}),
        platsbanken_ad(3, headline="Dataingenjör", description={"text_formatted": IN_SWEDISH}),
        # The same again in another town: one job in two places
        platsbanken_ad(4, workplace_address={"municipality": "Malmö", "country": "Sverige"}),
        # The same words at another employer: another job
        platsbanken_ad(5, employer={"name": "Ankarplats AB"}),
        platsbanken_ad(6, last_publication_date="2027-01-02T12:00:00", headline="Tester"),
    ]
    result = await read(session, site)
    assert (result.created, result.merged) == (4, 1)
    first, second, third, last = await jobs_now(session)
    assert (first.company_name, first.cities) == ("Skärgårdens Automater", ["Gothenburg", "Malmö"])
    assert (second.company_name, third.company_name) == ("Fyrljus", "Ankarplats")
    assert first.stated == {"closes_on": "2027-01-31"}
    assert site.open_jobs == 4

    # Nothing new, so everything stays but the one that has come to its last day.
    stream.ads = []
    assert (await read(session, site, NOW + timedelta(hours=4))).closed == 1
    assert last not in await jobs_now(session)
    # One is taken down, and one goes on in Swedish.
    stream.ads = [
        taken_down(2),
        taken_down(99),
        platsbanken_ad(5, description={"text_formatted": IN_SWEDISH}),
    ]
    assert (await read(session, site, NOW + timedelta(hours=8))).closed == 2
    assert [job.id for job in await jobs_now(session)] == [first.id]


@pytest.mark.db
async def test_there_is_only_so_much_room(
    session: AsyncSession, site: Company, stream: Stream, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("landswell.jobs.sites.MOST_JOBS", 2)
    stream.ads = [
        platsbanken_ad(
            number, headline=f"Developer {number}", publication_date=f"2026-12-0{number}"
        )
        for number in (1, 2, 3)
    ]
    await read(session, site)
    assert [job.title for job in await jobs_now(session)] == ["Developer 3", "Developer 2"]
    # Those that are here are kept up to date all the same.
    stream.ads = [platsbanken_ad(2, headline="Developer 2, Python")]
    await read(session, site)
    assert [job.title for job in await jobs_now(session)] == ["Developer 3", "Developer 2, Python"]


@pytest.mark.db
async def test_a_site_that_was_silent_is_read_from_the_start(
    session: AsyncSession, site: Company, stream: Stream
) -> None:
    site.read_to = NOW - timedelta(hours=4)
    stream.ads = [platsbanken_ad(1, last_publication_date="2027-06-01T23:59:59")]
    await read(session, site)
    stream.status = 503
    with pytest.raises(SourceError, match="Platsbanken had a problem"):
        await read(session, site)
    later = NOW + timedelta(days=15)
    await close_unread_jobs(session, later)
    await session.commit()
    assert await jobs_now(session) == []
    stream.status = 200
    await session.refresh(site)
    await read(session, site, later)
    assert stream.asked[-1][0] == "2026-11-18T10:00:00"
    assert len(await jobs_now(session)) == 1


@pytest.mark.db
async def test_remote_jobs(session: AsyncSession, remote: Remote) -> None:
    site = await add_company(session, "himalayas", ats="himalayas", board_token="remote")
    day = 24 * 60 * 60
    remote.jobs = {
        "data engineer": [
            himalayas_job("one"),
            himalayas_job("two", title="Analytics Engineer"),
            himalayas_job("three", title="Sales Manager"),
            himalayas_job("four", title="Data Scientist", pubDate=1798696088 - 20 * day),
        ],
        "data scientist": [himalayas_job("four", title="Data Scientist")],
    }
    await read(session, site)
    jobs = await jobs_now(session)
    assert [job.title for job in jobs] == ["Data Engineer", "Analytics Engineer", "Data Scientist"]
    assert (jobs[0].stated or {})["salary"]["high"] == 94000
    # Until a page is empty
    assert [page for title, page in remote.pages if title == "data engineer"] == [1, 2, 3]
    assert remote.looked_at == []

    # Later it reads on until it meets what it had, and looks whether the others are still up.
    remote.pages, remote.closed = [], {"two"}
    remote.jobs = {
        "data engineer": [
            himalayas_job("five", title="Data Platform Engineer", pubDate=1798696088 + 2 * day),
            himalayas_job("four", title="Data Scientist", pubDate=1798696088 - 20 * day),
        ]
    }
    later = NOW + timedelta(hours=4)
    await read(session, site, later)
    assert [page for title, page in remote.pages if title == "data engineer"] == [1]
    assert sorted(remote.looked_at) == ["one", "two"]
    titles = [job.title for job in await jobs_now(session)]
    assert titles == ["Data Engineer", "Data Scientist", "Data Platform Engineer"]
    seen = await session.scalar(
        select(JobPosting.read_at).where(JobPosting.external_id == "fyrljus/one")
    )
    assert seen == later


# The same job in two places


@pytest.mark.db
async def test_a_job_moves_on_to_the_other_site(
    session: AsyncSession, site: Company, stream: Stream
) -> None:
    other = await add_company(session, "himalayas", ats="himalayas", board_token="remote")
    stream.ads = [platsbanken_ad(1, employer={"name": "Fyrljus AB"})]
    await read(session, site)
    [job] = await jobs_now(session)
    same = himalayas.normalize(himalayas_job(description=AD, locationRestrictions=["Sweden"]))
    assert same is not None
    later = NOW + timedelta(hours=1)
    await ingest_board(session, other, [same], changes=Changes(), now=later)
    await session.commit()
    assert [each.company_id for each in await jobs_now(session)] == [site.id]
    stream.ads = [taken_down(1)]
    await read(session, site, NOW + timedelta(hours=4))
    [now] = await jobs_now(session)
    assert (now.id, now.company_id, now.url) == (job.id, other.id, same.url)
    assert now.apply_url == same.apply_url
    # And when it's gone there too, it's over.
    gone = Changes({"fyrljus/data-engineer"})
    await ingest_board(session, other, [], changes=gone, now=NOW + timedelta(hours=5))
    await session.commit()
    assert await jobs_now(session) == []


@pytest.mark.db
async def test_an_employers_own_ad_stays_and_the_other_becomes_a_link(
    session: AsyncSession, site: Company, stream: Stream
) -> None:
    own = await add_company(session, "skargarden", name="Skärgårdens Automater")
    there = posting("7", description_html=f"{AD}<p>Our benefits.</p>", locations=["Gothenburg"])
    await ingest_board(session, own, [there], now=NOW)
    await session.commit()
    stream.ads = [
        platsbanken_ad(1),
        platsbanken_ad(2, headline="Platform Engineer"),
        platsbanken_ad(3, workplace_address={"municipality": "Kiruna", "country": "Sverige"}),
    ]
    await read(session, site)
    jobs = await jobs_now(session)
    assert [(job.title, job.company_id) for job in jobs] == [
        ("Data Engineer", own.id),
        ("Platform Engineer", site.id),
        ("Data Engineer", site.id),
    ]
    assert jobs[0].url == there.url
    assert "benefits" in jobs[0].description_text

    # The employer has filled it. What the site says doesn't count.
    await ingest_board(session, own, [], now=NOW + timedelta(hours=1))
    await session.commit()
    assert len(await jobs_now(session)) == 2
    stream.ads = [platsbanken_ad(1, number_of_vacancies=2)]
    await read(session, site, NOW + timedelta(hours=4))
    assert len(await jobs_now(session)) == 2


@pytest.mark.db
async def test_an_employers_own_board_takes_over(
    session: AsyncSession, site: Company, stream: Stream
) -> None:
    stream.ads = [
        platsbanken_ad(1, application_details={"url": "https://jobs.example.com/apply"}),
        # An ad in other words, with a link to the one on their board
        platsbanken_ad(
            2,
            headline="Platform engineer wanted",
            application_details={
                "url": "https://job-boards.greenhouse.io/skargarden/jobs/8?gh_src=platsbanken"
            },
        ),
    ]
    await read(session, site)
    first, second = await jobs_now(session)
    own = await add_company(session, "skargarden", name="Skärgårdens Automater AB")
    board = "https://job-boards.greenhouse.io/skargarden/jobs"
    ads = [
        posting("7", url=f"{board}/7", description_html=AD, locations=["Gothenburg, Sweden"]),
        posting("8", url=f"{board}/8", title="Platform Engineer", locations=["Stockholm"]),
    ]
    result = await ingest_board(session, own, ads, now=NOW + timedelta(hours=1))
    await session.commit()
    assert (result.created, result.merged) == (0, 2)
    jobs = await jobs_now(session)
    assert [(job.id, job.company_id, job.url) for job in jobs] == [
        (first.id, own.id, f"{board}/7"),
        (second.id, own.id, f"{board}/8"),
    ]
    assert jobs[1].title == "Platform Engineer"
    assert jobs[0].stated is None
    # The ad on the site ends. The job goes on.
    stream.ads = [taken_down(1)]
    await read(session, site, NOW + timedelta(hours=4))
    assert len(await jobs_now(session)) == 2
    assert own.open_jobs == 2


# What people see


@pytest.mark.db
async def test_how_a_job_on_a_site_looks(
    session: AsyncSession,
    site: Company,
    stream: Stream,
    client: httpx.AsyncClient,
    make_token: Any,
) -> None:
    site.website = "https://arbetsformedlingen.se/platsbanken"
    own = await add_company(session, "skargarden", name="Skärgårdens Automater")
    await ingest_board(
        session, own, [posting("7", description_html=AD, locations=["Gothenburg"])], now=NOW
    )
    stream.ads = [platsbanken_ad(1), platsbanken_ad(2, employer={"name": "Fyrljus AB"})]
    await read(session, site)
    here = auth(make_token())

    listed = (await client.get("/jobs?places=all", headers=here)).json()["items"]
    by_name = {job["company"]["name"]: job for job in listed}
    assert by_name["Fyrljus"]["found_on"] == "Platsbanken"
    assert by_name["Fyrljus"]["company"] == {
        "id": None, "slug": None, "key": "fyrljus", "name": "Fyrljus", "website": None,
    }  # fmt: skip
    assert by_name["Skärgårdens Automater"]["found_on"] is None
    page = "https://arbetsformedlingen.se/platsbanken/annonser"
    for name, number in (("Fyrljus", 2), ("Skärgårdens Automater", 1)):
        job = (await client.get(f"/jobs/{by_name[name]['id']}", headers=here)).json()
        assert job["listings"] == [{"site": "Platsbanken", "url": f"{page}/{number}"}]

    filters = (await client.get("/jobs/filters?places=all", headers=here)).json()
    assert [(each["label"], each["count"]) for each in filters["companies"]] == [
        ("Skärgårdens Automater", 1),
        ("Platsbanken (any employer)", 1),
    ]
    assert (filters["company_count"], filters["sites"]) == (1, ["Platsbanken"])
    only = await client.get("/jobs?places=all&company=platsbanken", headers=here)
    assert [job["company"]["name"] for job in only.json()["items"]] == ["Fyrljus"]

    employers = (await client.get("/companies", headers=here)).json()
    assert [each["name"] for each in employers] == ["Skärgårdens Automater"]
    [there] = (await client.get("/companies/sites", headers=here)).json()
    assert (there["name"], there["open_jobs"], there["last_error"]) == ("Platsbanken", 1, None)
    known = (await client.get("/employers/fyrljus", headers=here)).json()
    assert known["website"] is None
