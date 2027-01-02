"""What the ads of one month ask for, next to those of the month before."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import Company, Job, JobRequirements, MarketMonth
from landswell.insights.months import (
    ENOUGH,
    FIRST,
    Compared,
    NamedPay,
    SkillShare,
    count_months,
    kinds_of,
    months_before,
    read_trends,
)
from tests.conftest import TokenFactory, auth
from tests.matching_helpers import add_ads, add_person

NOW = datetime(2027, 2, 10, 9, tzinfo=UTC)
JANUARY, FEBRUARY = date(2027, 1, 1), date(2027, 2, 1)


def test_months_and_kinds() -> None:
    assert months_before(date(2027, 1, 1), 1) == date(2026, 12, 1)
    assert months_before(date(2026, 12, 1), -2) == FEBRUARY
    assert months_before(FEBRUARY, 14) == date(2025, 12, 1)
    assert kinds_of(["ml", "data_engineering", "backend", "no such role"]) == ["data", "software"]


def counted(ads: int, asked: dict[str, int], *, places: Any = None, pay: Any = None) -> Any:
    return {
        "places": places or {},
        "skills": {"data": {"ads": ads, "asked": asked}},
        "pay": {"finland": pay or [0, 0], "elsewhere": [0, 0]},
    }


async def add_month(session: AsyncSession, month: date, counts: Any) -> None:
    session.add(MarketMonth(month=month, counts=counts, counted_at=NOW))


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_counting_the_ads_of_a_month(app: FastAPI) -> None:
    async with app.state.sessionmaker() as session:
        ids = await add_ads(
            session,
            ("Data Engineer", ["Python", "Amazon S3"], "Helsinki, Finland"),
            ("Data Scientist", ["Python", "SQL"], "Berlin, Germany"),
            ("Backend Developer", ["Java", "Python"], "Tampere, Finland"),
            ("Data Analyst", ["SQL"], "Espoo, Finland"),
            ("Machine Learning Engineer", ["Python"], "Oulu, Finland"),
        )
        january = datetime(2027, 1, 20, tzinfo=UTC)
        await session.execute(update(Job).values(listed_at=january, published_at=january))
        await session.execute(
            update(Company).values(created_at=NOW - timedelta(days=5), last_success_at=NOW)
        )
        # This one came up in February, and a board without dates brings this one on its first day.
        await session.execute(update(Job).where(Job.id == ids[3]).values(listed_at=NOW))
        await session.execute(
            update(Job)
            .where(Job.id == ids[4])
            .values(published_at=None, listed_at=NOW - timedelta(days=5))
        )
        await session.execute(
            update(JobRequirements)
            .where(JobRequirements.job_id == ids[0])
            .values(salary={"low": 1})
        )
        await session.commit()

        assert await count_months(session, NOW) == 3
        await session.commit()
        rows = {row.month: row.counts for row in await session.scalars(select(MarketMonth))}
        assert min(rows) == FIRST
        [(slug, kinds)] = rows[JANUARY]["places"].items()
        assert kinds == {"data": [1, 1], "software": [1, 0]}
        # Something that one ad asks for says nothing about a month.
        assert rows[JANUARY]["skills"]["data"] == {"ads": 2, "asked": {"python": 2}}
        assert rows[JANUARY]["pay"] == {"finland": [1, 2], "elsewhere": [0, 1]}
        assert rows[FEBRUARY]["places"] == {slug: {"data": [1, 0]}}

        # Once a day is enough.
        assert await count_months(session, NOW + timedelta(hours=3)) == 0
        # A month that's long gone keeps its numbers, also when its ads are deleted.
        await session.execute(update(Job).values(listed_at=NOW))
        later = NOW + timedelta(days=55)
        assert await count_months(session, later) == 3
        await session.commit()
        kept = select(MarketMonth.counts).where(MarketMonth.month == JANUARY)
        assert (await session.scalar(kept))["pay"] == rows[JANUARY]["pay"]


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_two_months_side_by_side(app: FastAPI) -> None:
    march = datetime(2027, 3, 5, tzinfo=UTC)
    async with app.state.sessionmaker() as session:
        for slug, ats, joined, read in (
            ("old", "lever", datetime(2026, 12, 21, tzinfo=UTC), march),
            ("site", "platsbanken", datetime(2027, 1, 2, tzinfo=UTC), march),
            # It came much later, and would look like a rise.
            ("new", "lever", march, march),
            # Its board has been silent for weeks, which would look like a fall.
            ("silent", "lever", datetime(2026, 12, 21, tzinfo=UTC), march - timedelta(days=30)),
        ):
            session.add(
                Company(
                    slug=slug,
                    name=slug.title(),
                    ats=ats,
                    board_token=slug,
                    created_at=joined,
                    last_success_at=read,
                )
            )
        places = {slug: {"data": [3, 4]} for slug in ("old", "site", "new", "silent")}
        await add_month(
            session,
            JANUARY,
            counted(200, {"python": 120, "dbt": 20, "scala": 40, "sql": 100}, places=places),
        )
        fewer = {"old": {"data": [1, 0]}, "new": {"data": [30, 0]}}
        await add_month(
            session,
            FEBRUARY,
            counted(
                100,
                {"python": 61, "dbt": 25, "scala": 8, "sql": 55},
                places=fewer,
                pay=[26, 104],
            ),
        )
        await session.commit()

        found = await read_trends(session, ["data_engineering"], {"dbt"}, march)
        assert found is not None
        [trend] = found.kinds
        assert [(each.finland, each.elsewhere, each.complete) for each in trend.months] == [
            (6, 8, True),
            (1, 0, True),
        ]
        assert (found.employers, found.sites) == (1, 1)
        assert trend.compared == Compared(JANUARY, FEBRUARY)
        assert trend.more == [SkillShare("dbt", known=True, now=25, before=10)]
        assert trend.less == [SkillShare("Scala", known=False, now=8, before=20)]
        assert found.pay == [NamedPay(FEBRUARY, 25)]

        # A kind of work with few ads is only counted.
        other = await read_trends(session, ["backend"], set(), march)
        assert other is not None and other.kinds[0].compared is None
        assert await read_trends(session, [], set(), march) is None


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_a_few_ads_say_nothing(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    user_id = uuid.uuid4()
    headers = auth(make_token(user_id=user_id))
    async with app.state.sessionmaker() as session:
        await add_ads(session, ("Data Engineer", ["Python"], "Helsinki, Finland"))
        await add_person(session, user_id)
        await session.execute(update(Company).values(last_success_at=datetime.now(UTC)))
        await session.commit()
    assert (await client.get("/insights", headers=headers)).json()["trends"] is None

    this = datetime.now(UTC).date().replace(day=1)
    async with app.state.sessionmaker() as session:
        await add_month(session, months_before(this, 1), counted(ENOUGH - 1, {"python": 40}))
        await add_month(session, this, counted(ENOUGH, {"python": 10}, pay=[9, 10]))
        await session.commit()
    trends = (await client.get("/insights", headers=headers)).json()["trends"]
    [trend] = trends["kinds"]
    assert (trend["kind"], trend["label"]) == ("data", "Data and AI")
    assert (trend["compared"], trend["more"], trend["less"]) == (None, [], [])
    assert trends["pay"] == []
    assert trend["months"][1] == {
        "month": this.isoformat(),
        "finland": 0,
        "elsewhere": 0,
        "complete": False,
    }
