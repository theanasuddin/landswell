from datetime import UTC, datetime

import httpx
import pytest
import respx

from landswell.sources.base import Board, BoardNotFound, SourceError, make_client
from landswell.sources.registry import source_for
from landswell.sources.smartrecruiters import SmartRecruitersSource
from tests.sources_fixtures import (
    TEAMTAILOR_RSS,
    ashby_job,
    greenhouse_job,
    lever_posting,
    personio_feed,
    personio_position,
    recruitee_offer,
    smart_ad,
    smart_posting,
    workable_job,
)


@respx.mock
async def test_greenhouse() -> None:
    respx.get("https://boards-api.greenhouse.io/v1/boards/wolt/jobs?content=true").respond(
        json={"jobs": [greenhouse_job(), greenhouse_job(2, title="")]}
    )

    async with make_client() as client:
        jobs = await source_for("greenhouse").fetch(client, Board("greenhouse", "wolt"))

    assert len(jobs) == 1
    job = jobs[0]
    assert job.external_id == "4518015009"
    assert job.description_html == "<p>Build data pipelines with Python &amp; SQL.</p>"
    assert job.locations == ["Helsinki, Finland"]
    assert job.department == "Engineering"
    assert job.employment_type == "full_time"
    assert job.language == "en"
    assert job.published_at == datetime(2026, 11, 25, 18, 39, 37, tzinfo=UTC)
    assert "content" not in job.raw


@respx.mock
async def test_greenhouse_eu_boards_use_the_eu_host() -> None:
    route = respx.get("https://boards.eu.greenhouse.io/v1/boards/supermetricsoy/jobs").respond(
        json={"jobs": [greenhouse_job(location={"name": "Remote - Finland"})]}
    )

    async with make_client() as client:
        board = Board("greenhouse", "supermetricsoy", "eu")
        jobs = await source_for("greenhouse").fetch(client, board)

    assert route.called
    assert jobs[0].work_mode == "remote"


@respx.mock
async def test_lever_joins_the_ad_sections() -> None:
    respx.get("https://api.eu.lever.co/v0/postings/netlight?mode=json").respond(
        json=[lever_posting()]
    )

    async with make_client() as client:
        jobs = await source_for("lever").fetch(client, Board("lever", "netlight", "eu"))

    job = jobs[0]
    assert job.title == "Machine Learning Engineer"
    assert job.description_html == (
        "<div>Join us.</div><h3>What you will do</h3><ul><li>Train models</li></ul>"
        "<div>Apply by Friday.</div>"
    )
    assert job.locations == ["Stockholm", "Helsinki"]
    assert job.country_codes == ["SE"]
    assert job.work_mode == "hybrid"
    assert job.employment_type == "full_time"
    assert job.apply_url and job.apply_url.endswith("/apply")
    assert "lists" not in job.raw and "description" not in job.raw


@respx.mock
async def test_ashby_skips_unlisted_jobs_and_reads_places() -> None:
    respx.get("https://api.ashbyhq.com/posting-api/job-board/supercell").respond(
        json={"jobs": [ashby_job(), ashby_job("hidden", isListed=False)]}
    )

    async with make_client() as client:
        jobs = await source_for("ashby").fetch(client, Board("ashby", "supercell"))

    assert [job.external_id for job in jobs] == ["84a27985-38f0-43aa-a0f3-9bbc93b3b512"]
    job = jobs[0]
    assert job.locations == ["Helsinki, Finland", "Remote - Europe, Portugal"]
    assert job.work_mode == "hybrid"
    assert job.employment_type == "full_time"
    assert job.department == "Platform"
    assert "descriptionHtml" not in job.raw


@respx.mock
async def test_recruitee() -> None:
    respx.get("https://happeo.recruitee.com/api/offers/").respond(
        json={"offers": [recruitee_offer()]}
    )

    async with make_client() as client:
        jobs = await source_for("recruitee").fetch(client, Board("recruitee", "happeo"))

    job = jobs[0]
    assert job.description_html == "<p>Analyse product data.</p><ul><li>SQL</li></ul>"
    assert job.locations == ["Helsinki, Uusimaa, Finland"]
    assert job.country_codes == ["FI"]
    assert job.work_mode == "hybrid"
    assert job.employment_type == "contract"
    assert job.published_at == datetime(2026, 5, 29, 12, 7, 10, tzinfo=UTC)
    assert job.company_name == "Happeo"


@respx.mock
async def test_teamtailor_reads_the_rss_feed_on_a_custom_domain() -> None:
    respx.get("https://career.eficode.com/jobs.rss").respond(
        content=TEAMTAILOR_RSS.encode(), headers={"Content-Type": "application/rss+xml"}
    )

    async with make_client() as client:
        board = Board("teamtailor", "career.eficode.com")
        jobs = await source_for("teamtailor").fetch(client, board)

    first, second = jobs
    assert first.external_id == "1d39100d-b6c4-4204-a801-bf23da635df4"
    assert first.locations == ["Helsinki, Finland", "Tampere, Finland"]
    assert first.work_mode == "hybrid"
    assert first.company_name == "Siili Solutions"
    assert first.department == "Data"
    assert first.description_html == "<p>We make AI real.</p>"
    assert second.work_mode == "onsite"
    assert second.employment_type == "thesis"
    assert second.locations == []


@respx.mock
async def test_teamtailor_rejects_entity_expansion() -> None:
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]>'
        "<rss><channel><item><title>&lol;</title></item></channel></rss>"
    )
    respx.get("https://siili.teamtailor.com/jobs.rss").respond(content=bomb.encode())

    async with make_client() as client:
        with pytest.raises(SourceError):
            await source_for("teamtailor").fetch(client, Board("teamtailor", "siili"))


@pytest.mark.parametrize(
    ("response", "retryable", "message"),
    [
        (httpx.Response(404), False, "Ashby has no job board called 'nope'."),
        (httpx.Response(429), True, "Ashby asked us to slow down."),
        (httpx.Response(503), True, "Ashby had a problem on its side (status 503)."),
        (httpx.Response(403), False, "Ashby refused the request (status 403)."),
        (httpx.Response(200, text="<html>"), True, "Ashby sent something we couldn't read."),
    ],
)
@respx.mock
async def test_errors_are_plain_and_say_whether_to_retry(
    response: httpx.Response, retryable: bool, message: str
) -> None:
    respx.get("https://api.ashbyhq.com/posting-api/job-board/nope").mock(return_value=response)

    async with make_client() as client:
        with pytest.raises(SourceError) as caught:
            await source_for("ashby").fetch(client, Board("ashby", "nope"))

    assert str(caught.value) == message
    assert caught.value.retryable is retryable
    assert isinstance(caught.value, BoardNotFound) is (response.status_code == 404)


@respx.mock
async def test_timeouts_are_retryable() -> None:
    respx.get("https://api.lever.co/v0/postings/slow?mode=json").mock(
        side_effect=httpx.ConnectTimeout("slow")
    )

    async with make_client() as client:
        with pytest.raises(SourceError) as caught:
            await source_for("lever").fetch(client, Board("lever", "slow"))

    assert caught.value.retryable
    assert str(caught.value) == "Lever didn't answer in time."


def test_board_tokens_are_quoted_in_urls() -> None:
    url = source_for("ashby").board_url(Board("ashby", "Acme Careers/../x?y"))

    assert url == (
        "https://api.ashbyhq.com/posting-api/job-board/Acme%20Careers%2F..%2Fx%3Fy"
        "?includeCompensation=true"
    )


@respx.mock
async def test_workable() -> None:
    respx.get("https://apply.workable.com/api/v1/widget/accounts/example?details=true").respond(
        json={
            "name": "Example Oy",
            "description": None,
            "jobs": [
                workable_job(),
                # The same job in another place, which some boards list on its own.
                workable_job(
                    locations=[{"country": "Estonia", "countryCode": "EE", "city": "Tartu"}]
                ),
                workable_job("F6", title="Support Intern", telecommuting=True, locations=[]),
                workable_job("G7", title=""),
            ],
        }
    )

    async with make_client() as client:
        jobs = await source_for("workable").fetch(client, Board("workable", "example"))

    assert [job.external_id for job in jobs] == ["A1B2C3D4E5", "F6"]
    job, intern = jobs
    assert job.company_name == "Example Oy"
    assert job.url == "https://apply.workable.com/j/A1B2C3D4E5"
    assert job.apply_url == "https://apply.workable.com/j/A1B2C3D4E5/apply"
    # The office in Ulm is hidden on the employer's own page.
    assert job.locations == ["Tampere, Pirkanmaa, Finland", "Tartu, Estonia"]
    assert job.country_codes == ["FI", "EE"]
    assert job.employment_type == "full_time" and job.work_mode is None
    assert job.published_at == datetime(2026, 12, 15, tzinfo=UTC)
    assert "description" not in job.raw
    assert intern.locations == ["Tampere, Pirkanmaa, Finland"]
    assert (intern.work_mode, intern.employment_type) == ("remote", "internship")


@respx.mock
async def test_smartrecruiters_lists_page_by_page_and_opens_ads_one_by_one() -> None:
    home = "https://api.smartrecruiters.com/v1/companies/ExampleCranes/postings"
    board = Board("smartrecruiters", "ExampleCranes")

    def page(request: httpx.Request) -> httpx.Response:
        start = int(request.url.params["offset"])
        numbers = range(start + 1, min(start + 100, 230) + 1)
        listed = [smart_posting(number) for number in numbers]
        return httpx.Response(200, json={"totalFound": 230, "content": listed})

    respx.get(f"{home}/1").respond(json=smart_ad(1))
    respx.get(f"{home}/2").respond(json=smart_ad(2, active=False))
    respx.get(f"{home}/3").respond(404)
    respx.get(home).mock(side_effect=page)
    source = SmartRecruitersSource()
    async with make_client() as client:
        jobs = await source.fetch(client, board)
        opened = await source.open_ad(client, board, jobs[0])
        gone = [await source.open_ad(client, board, job) for job in jobs[1:3]]

    assert [job.external_id for job in jobs] == [str(number) for number in range(1, 231)]
    listed = jobs[0]
    assert not listed.opened and not listed.description_html
    assert listed.url == "https://jobs.smartrecruiters.com/ExampleCranes/1"
    assert (listed.company_name, listed.department) == ("Example Cranes", "Engineering")
    assert (listed.locations, listed.country_codes) == (["Hyvinkää, Finland"], ["FI"])
    assert (listed.work_mode, listed.employment_type) == ("hybrid", "full_time")
    # Nobody's name comes along.
    assert not {"creator", "customField"} & listed.raw.keys()
    assert opened and opened.opened
    assert opened.url.endswith("/1-data-engineer")
    assert opened.description_html == (
        "<h3>Job Description</h3><p>Move data.</p><h3>Qualifications</h3><ul><li>SQL</li></ul>"
        "<h3>Company Description</h3><p>We lift.</p>"
    )
    assert gone == [None, None]


@respx.mock
async def test_personio_reads_the_language_an_ad_is_written_in() -> None:
    home = "https://example.jobs.personio.de/xml"
    respx.get(f"{home}?language=en").respond(
        text=personio_feed(personio_position(1), personio_position(2, ad=""))
    )
    respx.get(home).respond(
        text=personio_feed(
            personio_position(1, ad="<p>Modelle trainieren.</p>"),
            personio_position(
                2, ad="<p>Daten pflegen.</p>", name="Datenpfleger", employmentType="permanent"
            ),
        )
    )

    async with make_client() as client:
        jobs = await source_for("personio").fetch(client, Board("personio", "example"))

    assert [(job.external_id, job.language) for job in jobs] == [("1", "en"), ("2", None)]
    job = jobs[0]
    assert job.description_html == "<h3>Your tasks &amp; more</h3><p>Train models.</p>"
    assert job.url == "https://example.jobs.personio.de/job/1"
    assert job.locations == ["Munich", "Berlin"]
    assert (job.department, job.employment_type) == ("Engineering", "part_time")
    assert job.published_at == datetime(2026, 12, 3, 10, 48, 46, tzinfo=UTC)
    assert "jobDescriptions" not in job.raw
    assert jobs[1].title == "Datenpfleger"
    assert jobs[1].description_html.endswith("<p>Daten pflegen.</p>")
