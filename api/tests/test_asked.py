"""What the open jobs in Finland ask for, on a page that anyone can read."""

from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import update

from landswell.db.models import Job
from landswell.insights import asked
from landswell.insights.asked import Opening, Pay, _asked  # pyright: ignore[reportPrivateUsage]
from tests.conftest import TokenFactory, auth
from tests.jobs_helpers import an_ad
from tests.matching_helpers import add_ads


def openings(count: int, *, employers: int = 3, **facts: Any) -> list[Opening]:
    values: dict[str, Any] = {
        "kinds": ["data"],
        "skills": frozenset({"python"}),
        "finnish": "not_mentioned",
        "years": None,
        "pay": None,
    }
    return [
        Opening(employer=f"Employer {number % employers}", **{**values, **facts})
        for number in range(count)
    ]


def test_a_skill_counts_once_several_employers_ask_for_it() -> None:
    of_one = openings(30, employers=1, skills=frozenset({"python", "kotlin"}))
    of_all = openings(6, skills=frozenset({"sql", "python"}))
    found = _asked("data", "Data and AI", of_one + of_all)
    assert (found.jobs, found.employers) == (36, 3)
    # One employer with thirty ads doesn't make Kotlin common.
    assert [(each.name, each.jobs) for each in found.skills] == [("Python", 36), ("SQL", 6)]


def test_finnish_and_years() -> None:
    found = _asked(
        "data",
        "Data and AI",
        [
            *openings(4, finnish="required", years=3),
            *openings(1, finnish="likely", years=4),
            *openings(2, finnish="plus", years=5),
            *openings(3, finnish="not_required", years=8),
            *openings(5),
        ],
    )
    assert found.finnish == {"not_asked": 8, "plus": 2, "needed": 5}
    assert (found.years, found.with_years) == (4, 10)
    # A few ads say nothing about the others.
    few = _asked("data", "Data and AI", openings(9, years=3))
    assert (few.years, few.with_years) == (None, 9)


def test_the_middle_of_the_pay() -> None:
    paying = [
        *openings(5, employers=5, pay=(4000, 5000)),
        *openings(5, employers=5, pay=(5130, 6240)),
        *openings(5, employers=5, pay=(9000, 12_000)),
    ]
    found = _asked("data", "Data and AI", [*paying, *openings(3)])
    assert found.pay == Pay(low=5100, high=6200, jobs=15)
    # Nine ads are too few, and so are three employers.
    assert _asked("data", "", openings(9, employers=5, pay=(4000, 5000))).pay is None
    assert _asked("data", "", openings(20, employers=3, pay=(4000, 5000))).pay is None


@pytest.mark.parametrize(
    ("low", "high", "currency", "per", "comes_to"),
    [
        (4000, 5000, "EUR", "month", (4000, 5000)),
        (60_000, 72_000, "EUR", "year", (5000, 6000)),
        (4000, None, "EUR", "month", (4000, 4000)),
        (None, 5000, "EUR", "month", (5000, 5000)),
        (None, None, "EUR", "month", None),
        (20, 30, "EUR", "hour", None),
        (40_000, 50_000, "SEK", "month", None),
    ],
)
def test_pay_in_a_month(
    low: float | None, high: float | None, currency: str, per: str, comes_to: Any
) -> None:
    said = {"low": low, "high": high, "currency": currency, "per": per, "text": ""}
    assert asked._a_month(said) == comes_to  # pyright: ignore[reportPrivateUsage]


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_anyone_can_read_what_jobs_in_finland_ask_for(
    app: FastAPI,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nothing = (await client.get("/numbers/skills")).json()
    assert (nothing["all"]["jobs"], nothing["kinds"]) == (0, [])

    monkeypatch.setattr(asked, "ENOUGH_JOBS", 2)
    monkeypatch.setattr(asked, "ENOUGH_EMPLOYERS", 2)
    monkeypatch.setattr(asked, "SEVERAL", 2)
    await fill(app)
    # Somebody's own ad stays theirs, also as a number.
    own = an_ad(
        "Data Engineer",
        "Kivilaakso",
        "We're looking for a data engineer for our team in Helsinki. " * 4
        + "You know Python and Kafka.",
        location="Helsinki",
    )
    added = await client.post("/jobs", json=own, headers=auth(make_token()))
    assert added.status_code == 200, added.text

    found = (await client.get("/numbers/skills")).json()
    [data] = found["kinds"]
    assert (data["key"], data["name"], data["jobs"], data["employers"]) == (
        "data", "Data and AI", 3, 3,
    )  # fmt: skip
    assert data["skills"][0] == {"slug": "python", "name": "Python", "jobs": 3}
    # Data and the one software job. Sales and the job in Berlin aren't here.
    assert (found["all"]["jobs"], found["all"]["name"]) == (4, "All tech jobs")


async def fill(app: FastAPI) -> None:
    """Four ads in Finland from as many employers, one for a seller and one in Berlin."""
    async with app.state.sessionmaker() as session:
        ids = await add_ads(
            session,
            ("Data Engineer", ["Python", "SQL"], "Helsinki, Finland"),
            ("Data Scientist", ["Python", "SQL"], "Tampere, Finland"),
            ("Machine Learning Engineer", ["Python"], "Oulu, Finland"),
            ("Backend Developer", ["Java"], "Espoo, Finland"),
            ("Account Executive", ["Salesforce"], "Helsinki, Finland"),
            ("Data Analyst", ["Python"], "Berlin, Germany"),
        )
        for number, job_id in enumerate(ids):
            named = update(Job).where(Job.id == job_id).values(company_name=f"Employer {number}")
            await session.execute(named)
        await session.commit()
