"""Valtiolle.fi and Kuntarekry, the job sites of the Finnish public sector."""

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import respx
from fastapi import FastAPI
from lxml.etree import fromstring
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import Company, Job
from landswell.jobs.ingest import IngestResult
from landswell.jobs.reading import facts_in_ad
from landswell.jobs.sites import read_site
from landswell.sources.base import NormalizedJob, SourceError, make_client
from landswell.sources.public_sector import PAGE, PublicSector
from tests.jobs_helpers import add_company
from tests.sources_fixtures import public_ad, public_feed

NOW = datetime(2027, 1, 2, 9, 0, tzinfo=UTC)
STATE = PublicSector("valtiolle", "valtiolle.fi")
IN_ENGLISH = (
    '<p class="lead">We look after the lighthouses, and you teach machines to read the weather.'
    "</p><ul><li>You have experience with Python and machine learning.</li></ul>"
)


def job_of(**fields: str) -> NormalizedJob | None:
    return STATE.normalize(fromstring(public_ad(**fields)))


def test_an_ad_becomes_a_job() -> None:
    job = job_of()
    assert job is not None
    assert (job.source, job.external_id, job.title) == ("valtiolle", "27567", "Data-analyytikko")
    assert (job.company_name, job.department) == ("Majakkavirasto", None)
    assert job.url == job.apply_url == "https://valtiolle.fi/en/jobs/data-analyytikko-27567/"
    assert (job.locations, job.country_codes) == (["Helsinki, Finland", "Vaasa, Finland"], ["FI"])
    assert (job.work_mode, job.employment_type) == ("hybrid", "full_time")
    assert job.published_at == datetime(2026, 12, 30, 6, 41, tzinfo=UTC)
    assert job.closes_on == date(2027, 1, 18)
    assert job.ends_at == datetime(2027, 1, 18, 14, 15, tzinfo=UTC)


def test_what_stands_beside_an_ad_is_read_with_it() -> None:
    job = job_of()
    assert job is not None
    assert "<h3>Palkkaus</h3><p>Tehtävän palkka on noin 4 200 €/kk.</p>" in job.description_html
    _, salary, contacts = facts_in_ad(job.description_html, NOW.date(), ["FI"])
    assert str(salary) == "€4,200 a month"
    assert [contact.email for contact in contacts] == ["aino.esimerkki@example.com"]
    # An ad in English has headings in English, and a bare number is what it pays in a month.
    job = job_of(jobtitle="AI Specialist", jobdescription=IN_ENGLISH, salary="3000 \u2013 3460")
    assert job is not None
    assert "<h3>Salary</h3><p>3000 \u2013 3460 €/month</p>" in job.description_html
    _, salary, _ = facts_in_ad(job.description_html, NOW.date(), ["FI"])
    assert str(salary) == "€3,000 to €3,460 a month"


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        ("Tasopalkka 4612,69 €/kk", "€4,612.69 a month"),
        ("Tehtävän tasopalkka on 4918,16 euroa (KVTES)", "€4,918.16 a month"),
        ("Vaativuustaso 11, alkupalkka noin 3 800 \u2013 4 700 euroa", "€3,800 to €4,700 a month"),
        ("Palkkausjärjestelmä: vaativuustaso 08.06.", "None"),
    ],
)
def test_how_public_employers_name_the_pay(said: str, expected: str) -> None:
    job = job_of(salary=said)
    assert job is not None
    assert str(facts_in_ad(job.description_html, NOW.date(), ["FI"])[1]) == expected


def test_some_ads_have_their_html_as_elements() -> None:
    ad = public_ad(jobtitle="AI Specialist", jobdescription="HERE").replace("HERE", IN_ENGLISH)
    job = STATE.normalize(fromstring(ad))
    assert job is not None and job.description_html.startswith(IN_ENGLISH)


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"workremoteparamname": "Kokoaikainen tai osittainen etätyö"}, ("hybrid", "full_time")),
        ({"workremoteparamname": "Kokoaikainen etätyö"}, ("remote", "full_time")),
        ({"workremoteparamname": "Ei etätyömahdollisuutta"}, ("onsite", "full_time")),
        ({"workremoteparamname": ""}, (None, "full_time")),
        ({"employmenttype": "Määräaikainen"}, ("hybrid", "contract")),
        ({"employmenttype": "Fixed-term", "employment": "Full-time"}, ("hybrid", "contract")),
        ({"employment": "Osa-aikatyö"}, ("hybrid", "part_time")),
        ({"employment": "Korkeakouluharjoittelu"}, ("hybrid", "internship")),
    ],
)
def test_kinds_of_work(fields: dict[str, str], expected: tuple[str | None, str]) -> None:
    job = job_of(**fields)
    assert job is not None and (job.work_mode, job.employment_type) == expected


def test_only_jobs_in_software_data_ai_and_it_come_in() -> None:
    many = "<p>Tunnet SAP:n, Power BI:n ja SQL:n, ja Python on sinulle tuttu.</p>"
    assert job_of(jobtitle="Majakanvartija") is None
    assert job_of(jobtitle="Erityisasiantuntija (tietohallinto)") is not None
    # The title says nothing, the field does, and the ad asks for what our people know.
    assert job_of(jobtitle="Suunnittelija, varasto", jobdescription=many) is not None
    assert job_of(jobtitle="Suunnittelija, varasto", jobdescription=many, taskarea="") is None
    # An ad without an employer or a text is no use to anyone.
    assert job_of(organisationalunit="") is None
    assert job_of(jobdescription="") is None


def test_an_ad_without_a_date_has_none() -> None:
    job = job_of(publicationtimestart="1970-01-01T02:00:00+02:00", publicationtimeend="")
    assert job is not None
    assert (job.published_at, job.closes_on, job.ends_at) == (None, None, None)


# The whole list


class Feed:
    def __init__(self) -> None:
        self.ads: list[str] = []
        self.asked: list[str] = []
        self.answer: httpx.Response | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        address = urlsplit(str(request.url))
        assert parse_qs(address.query)["format"] == ["xml"]
        self.asked.append(address.path)
        if self.answer:
            return self.answer
        number = int(address.path.removeprefix("/en/jobs/").strip("/").removeprefix("page") or 1)
        return httpx.Response(200, text=public_feed(*self.ads[(number - 1) * PAGE : number * PAGE]))


@pytest.fixture
def feed() -> Any:
    with respx.mock(assert_all_called=False) as net:
        there = Feed()
        net.get(host="valtiolle.fi").mock(side_effect=there)
        yield there


@pytest.fixture
async def session(app: FastAPI, db: None) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


@pytest.fixture
async def site(session: AsyncSession) -> Company:
    return await add_company(session, "valtiolle", ats="valtiolle", board_token="all")


async def read(session: AsyncSession, site: Company, now: datetime = NOW) -> IngestResult:
    async with make_client() as client:
        result = await read_site(session, client, site, now)
    await session.commit()
    return result


async def titles(session: AsyncSession) -> list[str]:
    return list(await session.scalars(select(Job.title).where(Job.closed_at.is_(None))))


def others(count: int) -> list[str]:
    return [public_ad(f"other-{number}", jobtitle="Majakanvartija") for number in range(count)]


@pytest.mark.db
async def test_the_whole_list_is_read(session: AsyncSession, site: Company, feed: Feed) -> None:
    swedish = "<p>Vi söker dig som vill arbeta med data och bygga modeller för oss i Vasa.</p>"
    feed.ads = [
        *others(3 * PAGE),
        public_ad("1"),
        public_ad("2", jobtitle="AI Specialist", jobdescription=IN_ENGLISH),
        public_ad("3", jobtitle="Dataspecialist, AI-utvecklare", jobdescription=swedish),
        # The same ad again, because the list moved on while we read it
        public_ad("1"),
    ]
    result = await read(session, site)
    assert result.created == 2
    assert await titles(session) == ["Data-analyytikko", "AI Specialist"]
    assert sorted(feed.asked) == ["/en/jobs/", *(f"/en/jobs/page{n}/" for n in range(2, 7))]
    # It's a long list, so it rests longer than an employer's board.
    assert site.next_fetch_at == NOW + timedelta(hours=11)
    assert site.open_jobs == 2


@pytest.mark.db
async def test_an_ad_is_gone_when_it_was_missing_twice(
    session: AsyncSession, site: Company, feed: Feed
) -> None:
    feed.ads = [public_ad("1"), public_ad("2", jobtitle="Tietoturva-asiantuntija")]
    await read(session, site)
    feed.ads = [public_ad("2", jobtitle="Tietoturva-asiantuntija")]
    await read(session, site, NOW + timedelta(hours=11))
    assert len(await titles(session)) == 2
    await read(session, site, NOW + timedelta(hours=22))
    assert await titles(session) == ["Tietoturva-asiantuntija"]
    # And on its last day it goes by itself.
    await read(session, site, NOW + timedelta(days=17))
    assert await titles(session) == []


@pytest.mark.db
@pytest.mark.parametrize(
    ("answer", "words"),
    [
        (httpx.Response(200, text=public_feed()), "a list without jobs"),
        (httpx.Response(200, text="<!DOCTYPE html><html><body>Huolto</body></html>"), "couldn't"),
        (httpx.Response(200, text=""), "couldn't read"),
        (httpx.Response(503), "a problem on its side"),
        (httpx.Response(404), "no such page"),
    ],
)
async def test_what_goes_wrong_there_closes_nothing(
    session: AsyncSession, site: Company, feed: Feed, answer: httpx.Response, words: str
) -> None:
    feed.ads = [public_ad("1")]
    await read(session, site)
    feed.answer = answer
    with pytest.raises(SourceError, match=words):
        await read(session, site, NOW + timedelta(days=3))
    await session.rollback()
    assert await titles(session) == ["Data-analyytikko"]


async def test_a_page_with_signs_that_xml_does_not_know(feed: Feed) -> None:
    bad = public_ad("1", jobdescription="Python\x0b ja SQL &nbsp; HERE").replace("HERE", "R&D")
    feed.ads = [bad, public_ad("2", jobtitle="Ohjelmistokehittäjä")]
    async with make_client() as client:
        reading = await STATE.read(client, None, NOW, {})
    assert [job.external_id for job in reading.jobs] == ["1", "2"]
