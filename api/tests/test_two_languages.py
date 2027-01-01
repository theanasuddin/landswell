"""Ads that say everything twice: only one of their versions counts."""

from datetime import date
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update

from landswell.attachments.asked import asked_in
from landswell.db.models import Job, JobRequirements
from landswell.jobs.ingest import ingest_board
from landswell.jobs.reading import facts_in_ad, read_ads
from landswell.reading.blocks import parse_blocks
from landswell.reading.one_language import language_of, one_version, title_of
from landswell.reading.requirements import read_requirements
from tests.conftest import TokenFactory, auth
from tests.jobs_helpers import add_company, posting
from tests.two_languages import ENGLISH, FINNISH, SWEDISH, TITLE

ABOUT_US = (
    "<p>We are Hiillos Data, and we build tools for people who run warehouses. Our teams are in "
    "Tampere and in Tallinn, and we work with customers in nine countries. You can read more "
    "about us and about how we work on our site.</p>"
)


@pytest.mark.parametrize("ad", [FINNISH + ENGLISH, ENGLISH + FINNISH])
def test_the_english_half_counts_wherever_it_stands(ad: str) -> None:
    found = one_version(ad)

    assert (found.language, found.also_in) == ("en", ("fi",))
    assert found.blocks == parse_blocks(ENGLISH)


def test_without_english_the_first_one_counts() -> None:
    found = one_version(FINNISH + SWEDISH)

    assert (found.language, found.also_in) == ("fi", ("sv",))
    assert found.blocks == parse_blocks(FINNISH)
    [need] = [each for each in read_requirements("", FINNISH + SWEDISH, "fi").languages
              if each.need == "implied"]  # fmt: skip
    # Whoever knows one of the two can read the ad.
    assert need.codes == ("fi", "sv")


@pytest.mark.parametrize(
    ("ad", "language"), [(ENGLISH, "en"), (FINNISH, "fi"), (ABOUT_US + FINNISH, "fi")]
)
def test_an_ad_in_one_language_stays_whole(ad: str, language: str) -> None:
    found = one_version(ad)

    # "About us" in English doesn't make it an ad in English.
    assert (found.language, found.also_in) == (language, ())
    assert found.blocks == parse_blocks(ad)


@pytest.mark.parametrize(
    ("line", "language"),
    [
        ("Työskentelet meillä yhdessä tutkijoiden kanssa.", "fi"),
        ("You will work with researchers.", "en"),
        ("Du arbetar hos oss tillsammans med forskare.", "sv"),
        ("Du arbeitest bei uns mit der Forschung zusammen.", "de"),
        ("Trabajarás con los equipos de la empresa.", "es"),
        ("Tu travailleras avec les équipes de notre entreprise.", "fr"),
        ("Python, PostgreSQL, Kubernetes", None),
        ("Linux", None),
    ],
)
def test_what_a_line_is_written_in(line: str, language: str | None) -> None:
    assert language_of(line) == language


def test_nothing_is_asked_for_twice() -> None:
    found = read_requirements(TITLE, FINNISH + ENGLISH, "fi")

    assert [line.text for line in found.must] == [
        "A suitable master's degree", "Strong experience with Python",
        "Experience with Linux and parallel computing", "Good written and spoken English skills",
    ]  # fmt: skip
    assert [(need.codes, need.need) for need in found.languages] == [(("en",), "required")]
    assert found.finnish == "not_mentioned"
    asked = asked_in(FINNISH + ENGLISH).documents
    assert [(ask.what, ask.optional, ask.most_pages) for ask in asked] == [
        ("cv", False, None), ("letter", False, 2), ("work_sample", True, None),
        ("statement", True, None),
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("title", "said"),
    [
        (TITLE, "Research Software Engineer"),
        ("Software Engineer | Tutkimusohjelmistojen kehittäjä", "Software Engineer"),
        (
            "Engineer (RSE) -tehtävä, 2-4 tehtävää / Engineer (RSE) -position (2-4 positions)",
            "Engineer (RSE)",
        ),
        # Both halves are in the ad's English, or neither is, so nobody can say.
        ("Researcher / Engineer", "Researcher / Engineer"),
        ("Ohjelmistokehittäjä", "Ohjelmistokehittäjä"),
        ("Data/ML engineer", "Data/ML engineer"),
    ],
)
def test_half_of_the_title_is_enough(title: str, said: str) -> None:
    ad = one_version(FINNISH + ENGLISH + "<p>A researcher works with every engineer.</p>")
    assert title_of(title, ad) == said


def test_the_last_day_in_the_words_that_count() -> None:
    closing, _, _ = facts_in_ad(FINNISH + ENGLISH, date(2027, 1, 1), ["FI"])
    assert closing and closing.text == "The application deadline is 31 January 2027 at 23:59."
    # Only one half may have it.
    without = ENGLISH[: ENGLISH.index("<p>The application deadline")]
    closing, _, _ = facts_in_ad(FINNISH + without, date(2027, 1, 1), ["FI"])
    assert closing and closing.on == date(2027, 1, 31)


def test_two_jobs_in_one_title() -> None:
    assert title_of("Kehittäjä / Engineer", one_version(ENGLISH)) == "Kehittäjä / Engineer"


@pytest.mark.db
async def test_from_the_ad_to_its_page(
    db: None, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    headers = auth(make_token())

    async def ask(method: str, path: str, **body: Any) -> Any:
        response = await client.request(method, path, headers=headers, json=body or None)
        assert response.status_code == 200, response.text
        return response.json()

    facts = {"title": TITLE, "company": "Saarenranta University", "location": "Turku"}
    job = await ask("POST", "/jobs", html=FINNISH + ENGLISH, **facts)
    page = await ask("GET", f"/jobs/{job['id']}")

    assert (page["language"], page["also_in"], page["english"]) == ("en", ["fi"], None)
    assert len(page["requirements"]["must"]) == 4
    # Whoever reads the ad still sees all of it.
    assert "Motivaatiokirjeen" in page["description_html"]


@pytest.mark.db
async def test_a_title_from_before(
    db: None, app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    facts = {"title": TITLE, "company": "Saarenranta University", "html": FINNISH + ENGLISH}
    added = await client.post("/jobs", headers=auth(make_token()), json=facts)
    async with app.state.sessionmaker() as session:
        # What they wrote stays as it is, until the rules get better.
        assert await session.scalar(select(Job.title)) == TITLE
        await session.execute(update(Job).values(reader_version=10))
        await session.commit()
        assert await read_ads(session) == 1
        await session.commit()
        assert await session.scalar(select(Job.title)) == "Research Software Engineer"
    assert added.status_code == 200


@pytest.mark.db
async def test_ads_that_were_read_as_one_text(db: None, app: FastAPI) -> None:
    async with app.state.sessionmaker() as session:
        company = await add_company(session, "saarenranta")
        await ingest_board(session, company, [posting("1", description_html=FINNISH + ENGLISH)])
        # What an earlier version made of it
        await session.execute(update(Job).values(language="fi", reader_version=10))
        await session.commit()

        assert await read_ads(session) == 1
        await session.commit()
        assert await session.scalar(select(Job.language)) == "en"
        row = await session.scalar(select(JobRequirements))
        assert row and len(row.must) == 4 and row.finnish == "not_mentioned"
