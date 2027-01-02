"""Boards whose list comes without the ads: which ones get opened, and when."""

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from landswell.jobs import boards
from landswell.jobs.boards import Before, with_ads
from landswell.sources.base import Board, NormalizedJob, SourceError
from landswell.sources.smartrecruiters import SmartRecruitersSource

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)
BOARD = Board("smartrecruiters", "ExampleCranes")


def listed(number: int, title: str = "Data Engineer", country: str = "FI") -> NormalizedJob:
    return NormalizedJob(
        source="smartrecruiters",
        external_id=str(number),
        title=title,
        url=f"https://jobs.smartrecruiters.com/ExampleCranes/{number}",
        locations=["Hyvinkää, Finland" if country == "FI" else "Austin, TX, United States"],
        country_codes=[country],
        opened=False,
    )


class Ads:
    """Opens every ad, unless a test says that one doesn't answer or has gone."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.opened: list[str] = []
        self.broken: set[str] = set()
        self.gone: set[str] = set()
        monkeypatch.setattr(SmartRecruitersSource, "open_ad", self.open_ad)

    async def open_ad(
        self, client: httpx.AsyncClient, board: Board, job: NormalizedJob
    ) -> NormalizedJob | None:
        self.opened.append(job.external_id)
        if job.external_id in self.broken:
            raise SourceError("SmartRecruiters asked us to slow down.")
        if job.external_id in self.gone:
            return None
        job.opened = True
        return job

    async def read(
        self, jobs: Iterable[NormalizedJob], before: Before, wanted: str | None = None
    ) -> list[str]:
        async with httpx.AsyncClient() as client:
            read = await with_ads(client, BOARD, list(jobs), before, wanted=wanted, now=NOW)
        return [job.external_id for job in read]


@pytest.fixture
def ads(monkeypatch: pytest.MonkeyPatch) -> Ads:
    return Ads(monkeypatch)


def ago(hours: int) -> datetime:
    return NOW - timedelta(hours=hours)


async def test_new_ads_are_opened_first_and_old_ones_once_a_day(
    ads: Ads, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = Before(read_at={"1": ago(5), "2": ago(30), "3": ago(50)})
    jobs = [listed(number) for number in range(1, 6)]
    assert await ads.read(jobs, before) == ["1", "2", "3", "4", "5"]
    assert ads.opened == ["4", "5", "3", "2"]

    # With less time, those we know stay as they are, and a new one waits for the next reading.
    ads.opened.clear()
    monkeypatch.setattr(boards, "MOST_ADS", 1)
    jobs = [listed(number) for number in range(1, 6)]
    assert await ads.read(jobs, before) == ["1", "2", "3", "4"]
    assert ads.opened == ["4"]


async def test_jobs_elsewhere_are_not_opened(ads: Ads) -> None:
    jobs = [listed(1), listed(2, country="US"), listed(3, country="US"), listed(4, country="US")]
    before = Before(read_at={"4": ago(2)}, kept=frozenset({"4"}))
    # One that somebody asks for is, and one on somebody's board stays.
    assert await ads.read(jobs, before, wanted="3") == ["1", "3", "4"]
    assert ads.opened == ["3", "1"]


async def test_ads_that_do_not_answer(ads: Ads) -> None:
    before = Before(read_at={"1": ago(30)})
    ads.broken, ads.gone = {"1", "2"}, {"4"}
    jobs = [listed(number) for number in (1, 2, 3, 4)]
    assert await ads.read(jobs, before) == ["1", "3"]
    with pytest.raises(SourceError):
        await ads.read([listed(2), listed(3)], before, wanted="2")
    # When none of them answers, the board doesn't.
    with pytest.raises(SourceError):
        await ads.read([listed(1), listed(2)], before)
