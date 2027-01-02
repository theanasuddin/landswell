"""What leaves the database. The free plan lets 5 GB out in a month, and whole ads used that up once
(docs/decisions/0038)."""

import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager

import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import event, func, select, update
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.core.db import on_one_connection
from landswell.db.models import Job, JobPosting, JobRequirements, JobVector, MatchProfile
from landswell.jobs import refresh
from landswell.jobs.reading import read_ads
from landswell.jobs.search import JobRow, read_viewer, select_jobs
from landswell.jobs.visible import with_the_ad
from landswell.matching.meaning import embed_ads, embed_person
from landswell.matching.service import AD_COLUMNS, ads_in
from landswell.tasks.tick import run_tick
from tests.matching_helpers import EMBEDDINGS, add_ads, add_person, vectors_reply

pytestmark = pytest.mark.db

DATA = ("Data Engineer", ["Python", "SQL", "Spark", "Airflow"], "Helsinki, Finland")
BACKEND = ("Backend Developer", ["Java", "Kotlin", "Docker"], "Tampere, Finland")
AN_AD = {"description_html", "description_text"}


@pytest.fixture
async def session(db: None, app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


@contextmanager
def heard(app: FastAPI) -> Iterator[list[str]]:
    """The statements that go to the database in the meantime."""
    said: list[str] = []
    engine = app.state.sessionmaker.kw["bind"].sync_engine

    def listen(_conn: object, _cursor: object, statement: str, *_: object) -> None:
        said.append(statement)

    event.listen(engine, "before_cursor_execute", listen)
    try:
        yield said
    finally:
        event.remove(engine, "before_cursor_execute", listen)


# Whole ads


async def test_lists_of_jobs_come_without_the_ads(app: FastAPI, session: AsyncSession) -> None:
    [job_id, _] = await add_ads(session, DATA, BACKEND)
    user_id = uuid.uuid4()
    session.expunge_all()
    with heard(app) as said:
        rows = [JobRow(*row) for row in await session.execute(select_jobs(user_id))]
    assert len(rows) == 2
    [statement] = said
    assert not [name for name in (*AN_AD, "search_vector") if name in statement]
    with pytest.raises(InvalidRequestError, match="raiseload"):
        _ = rows[0].job.description_html
    # Whoever needs the ad afterwards gets it, also in a session that has the job already.
    job = await with_the_ad(session, job_id)
    assert "Airflow" in job.description_html
    assert "Airflow" in job.description_text
    with heard(app) as said:
        assert await with_the_ad(session, job_id) is job
    assert said == []


async def test_a_page_about_one_job_has_its_ad(session: AsyncSession) -> None:
    [job_id] = await add_ads(session, DATA)
    session.expunge_all()
    statement = select_jobs(uuid.uuid4(), with_ads=True).where(Job.id == job_id)
    row = JobRow(*(await session.execute(statement)).one())
    assert "Airflow" in row.job.description_html


async def test_what_only_the_database_needs_stays_there(session: AsyncSession) -> None:
    [job_id] = await add_ads(session, DATA)
    user_id = uuid.uuid4()
    await add_person(session, user_id)
    await read_viewer(session, user_id)
    session.expunge_all()
    job = await session.get_one(Job, job_id)
    posting = (await session.scalars(select(JobPosting))).one()
    known = await session.get_one(MatchProfile, user_id)
    for row, name in ((job, "search_vector"), (posting, "raw"), (known, "embedding")):
        with pytest.raises(InvalidRequestError, match="raiseload"):
            getattr(row, name)


# What ads ask for


async def test_what_an_ad_asks_for_is_fetched_once(app: FastAPI, session: AsyncSession) -> None:
    job_ids = await add_ads(session, DATA, BACKEND)
    look = select(*AD_COLUMNS).join(JobRequirements).order_by(Job.id)
    rows = (await session.execute(look)).all()
    with heard(app) as said:
        first = await ads_in(session, rows)
    assert len(said) == 1
    with heard(app) as said:
        assert await ads_in(session, rows) == first
    assert said == []
    assert first[job_ids[0]].title == "Data Engineer"
    assert [line["skills"] for line in first[job_ids[1]].must] == [["java"], ["kotlin"], ["docker"]]

    # After a new reading only that one is fetched again.
    html = "<h3>Requirements</h3><ul><li>Rust</li></ul>"
    await session.execute(
        update(Job).where(Job.id == job_ids[1]).values(description_html=html, reader_version=0)
    )
    await read_ads(session)
    rows = (await session.execute(look)).all()
    with heard(app) as said:
        now = await ads_in(session, rows)
    assert len(said) == 1
    assert now[job_ids[0]] == first[job_ids[0]]
    assert [line["skills"] for line in now[job_ids[1]].must] == [["rust"]]


# Vectors


@respx.mock
async def test_an_ad_that_says_the_same_keeps_its_vector(
    app: FastAPI, session: AsyncSession, settings: Settings
) -> None:
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    [job_id] = await add_ads(session, DATA)
    assert await embed_ads(session, settings) == 1
    # Newer rules read it again.
    await session.execute(update(Job).values(reader_version=0))
    assert await read_ads(session) == 1
    assert await embed_ads(session, settings) == 0
    # Other words do need another one.
    html = "<p>Somebody who sells our data.</p>"
    await session.execute(
        update(Job).values(description_html=html, description_text=html, reader_version=0)
    )
    assert await read_ads(session) == 1
    assert await embed_ads(session, settings) == 1
    assert await session.scalar(select(func.count()).select_from(JobVector)) == 1
    assert job_id


@respx.mock
async def test_scores_know_of_the_vector_they_never_see(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    user_id = uuid.uuid4()
    await add_ads(session, DATA, BACKEND)
    await add_person(session, user_id)
    while await embed_ads(session, settings):
        pass
    await embed_person(session, settings, user_id)
    viewer = await read_viewer(session, user_id)
    assert viewer.matcher is not None
    assert viewer.matcher.low is not None


# Connections


async def test_work_that_commits_often_keeps_its_connection(db: None, app: FastAPI) -> None:
    async with on_one_connection(app.state.sessionmaker) as session:
        pids: set[int] = set()
        for _ in range(3):
            pids.add(await session.scalar(select(func.pg_backend_pid())) or 0)
            await session.commit()
        # Also after something has gone wrong.
        with pytest.raises(Exception, match="division by zero"):
            await session.scalar(select(func.sqrt(1) / 0))
        await session.rollback()
        pids.add(await session.scalar(select(func.pg_backend_pid())) or 0)
    assert len(pids) == 1


@respx.mock
async def test_a_quiet_minute_opens_hardly_any_connections(
    session: AsyncSession, app: FastAPI, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    monkeypatch.setattr(refresh, "WATCHLIST", ())
    await add_ads(session, DATA, BACKEND)
    await add_person(session, uuid.uuid4())
    await run_tick(app.state.sessionmaker, settings=settings)
    opened: list[object] = []

    def count(connection: object, _record: object) -> None:
        opened.append(connection)

    engine = app.state.sessionmaker.kw["bind"].sync_engine
    event.listen(engine, "connect", count)
    try:
        done = await run_tick(app.state.sessionmaker, settings=settings)
    finally:
        event.remove(engine, "connect", count)
    assert (done.errors, done.ads_read, done.people_scored) == ([], 0, 1)
    # Its own, and one for a chore that works beside it
    assert len(opened) <= 2
