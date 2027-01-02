"""The weekly copy: what's in it, that nobody else can read it, and that it can be put back."""

import base64
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import func, select, text

from landswell.account.export import everything_about
from landswell.backup import copies, weekly
from landswell.backup.age import CannotOpen, lock, unlock
from landswell.backup.copies import (
    LEFT_OUT,
    CannotRestore,
    Copy,
    packed,
    put_back,
    rehearse,
    take,
    unpacked,
)
from landswell.backup.store import API, VERCEL_SAYS, CopyStore, StoreError
from landswell.backup.weekly import COPIES
from landswell.core.config import Settings
from landswell.db.models import Base, InternalSetting, Job, Profile, Task
from landswell.demo import DEMO_PERSON
from landswell.demo.stage import set_the_stage
from landswell.demo.visitors import welcome
from landswell.jobs import refresh
from landswell.scripts.restore import restore
from landswell.tasks.tick import run_tick
from landswell.tasks.trouble import find_trouble
from tests.conftest import TEST_SUPABASE_URL, TokenFactory, auth
from tests.everything_helpers import BOATS, fill_the_rest

PASSWORD = "a harbour in the fog"
# "hello", locked with `age --passphrase` 1.1.1 and the password above.
FROM_AGE = (
    "YWdlLWVuY3J5cHRpb24ub3JnL3YxCi0+IHNjcnlwdCBMaHpLSXA3SmpwdlhYVWUrZVZYaEZRIDE4CjdoNnpUM2hQ"
    "L09NYzJuc0hNSS8vaEJIdlordGJqSFBMZDRmV3pTdTBpencKLS0tIEx5QmhFanBZYjVWNTJ5R1dPVk52cTIyQ21m"
    "OVFhLzBiUlU5MzFqM0RWTmMK30oCW9eAeCmKABREI099c9EHdAU6IbeGbYe5GAKPZocSmOi2cA=="
)

TODAY = date(2027, 1, 4)


class Blob:
    """Vercel's store, as far as we use it."""

    address = "https://st0re.private.blob.vercel-storage.com"

    def __init__(self, router: respx.MockRouter) -> None:
        self.files: dict[str, bytes] = {}
        self.at: dict[str, datetime] = {}
        self.asked: list[httpx.Request] = []
        self.down = False
        router.route(url__startswith=API).mock(side_effect=self._api)
        router.get(url__startswith=self.address).mock(side_effect=self._file)

    def add(self, path: str, age: timedelta) -> None:
        self.files[path], self.at[path] = b"old", datetime.now(UTC) - age

    def _api(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request)
        if self.down:
            return httpx.Response(503, text="Not now")
        if request.method == "PUT":
            path = request.url.params["pathname"]
            self.files[path], self.at[path] = request.content, datetime.now(UTC)
        elif request.method == "POST":
            for path in json.loads(request.content)["urls"]:
                self.files.pop(path, None)
        else:
            # One at a time, like a store with more than a thousand files.
            found = sorted(p for p in self.files if p.startswith(request.url.params["prefix"]))
            at = int(request.url.params.get("cursor", "0"))
            blobs = [
                {
                    "pathname": path,
                    "size": len(self.files[path]),
                    "uploadedAt": self.at[path].isoformat().replace("+00:00", "Z"),
                }
                for path in found[at : at + 1]
            ]
            more = at + 1 < len(found)
            return httpx.Response(
                200, json={"blobs": blobs, "hasMore": more, "cursor": str(at + 1) if more else None}
            )
        return httpx.Response(200, json={})

    def _file(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request)
        file = self.files.get(request.url.path.removeprefix("/"))
        return httpx.Response(200, content=file) if file else httpx.Response(404)


@pytest.fixture
def blob() -> Iterator[Blob]:
    with respx.mock(assert_all_called=False) as router:
        router.post(f"{TEST_SUPABASE_URL}/storage/v1/object/list/cvs").respond(json=[])
        yield Blob(router)


@pytest.fixture(autouse=True)
def no_boards(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(refresh, "WATCHLIST", ())


@pytest.fixture
def backed_up(settings: Settings) -> Settings:
    return settings.model_copy(
        update={
            "blob_store_id": "St0re",
            "backup_password": SecretStr(PASSWORD),
            # No models: they aren't what this is about.
            "groq_api_key": None,
            "cloudflare_api_token": None,
        }
    )


@pytest.fixture
async def mira(app: FastAPI, db: None, monkeypatch: pytest.MonkeyPatch) -> uuid.UUID:
    """The demo's person has something in nearly every table. Here she's somebody with an
    account."""
    async with app.state.sessionmaker() as session:
        await set_the_stage(session, TODAY)
        await session.commit()
    monkeypatch.setattr(copies, "DEMO_PERSON", uuid.uuid4())
    return DEMO_PERSON


async def copy_of(app: FastAPI) -> Copy:
    async with app.state.sessionmaker() as session:
        return await take(session)


async def empty(app: FastAPI) -> None:
    async with app.state.sessionmaker() as session:
        for table in reversed(Base.metadata.sorted_tables):
            if table.name != InternalSetting.__tablename__:
                await session.execute(table.delete())
        await session.commit()


async def about(app: FastAPI, user_id: uuid.UUID) -> dict[str, Any]:
    async with app.state.sessionmaker() as session:
        everything = await everything_about(session, user_id)
    left_out = {"made_at", *LEFT_OUT}
    return {name: rows for name, rows in everything.items() if name not in left_out}


# The lock


@pytest.mark.parametrize("size", [0, 1, 64 * 1024, 64 * 1024 + 1, 200_000])
def test_what_is_locked_opens_again(size: int) -> None:
    data = bytes(range(256)) * (size // 256 + 1)
    locked = lock(data[:size], PASSWORD)
    assert unlock(locked, PASSWORD) == data[:size]
    assert size < 1000 or data[:1000] not in locked


def test_a_file_from_the_age_tool_opens() -> None:
    assert unlock(base64.b64decode(FROM_AGE), PASSWORD) == b"hello"


def test_nothing_opens_with_another_password_or_when_it_was_changed() -> None:
    locked = lock(b"boats" * 30_000, PASSWORD)
    with pytest.raises(CannotOpen, match="another password"):
        unlock(locked, "a harbour in the sun")
    middle = len(locked) // 2
    for changed in (
        locked[:-1],
        locked[: -(len(locked) % 65_552) or -65_552],
        locked + b"x",
        locked[:middle] + bytes([locked[middle] ^ 1]) + locked[middle + 1 :],
    ):
        with pytest.raises(CannotOpen, match="missing or was changed"):
            unlock(changed, PASSWORD)
    with pytest.raises(CannotOpen, match="isn't a file"):
        unlock(b"something else", PASSWORD)


def test_a_file_cannot_ask_for_endless_work() -> None:
    locked = lock(b"", PASSWORD)
    with pytest.raises(CannotOpen, match="isn't a file"):
        unlock(locked.replace(b" 17\n", b" 40\n", 1), PASSWORD)


# What's in it


@pytest.mark.db
async def test_a_copy_brings_everything_back(app: FastAPI, mira: uuid.UUID) -> None:
    await fill_the_rest(app, mira)
    before = await about(app, mira)
    copy = unpacked(packed(await copy_of(app)))
    async with app.state.sessionmaker() as session:
        await rehearse(session, copy)
        newest = await session.scalar(select(func.max(Job.id)))
    await empty(app)
    async with app.state.sessionmaker() as session:
        await put_back(session, copy)
    assert await about(app, mira) == before
    # A table without a row in this test could be missing from the copy, and nobody would notice.
    assert [part.table for part in copy.parts if not part.rows] == []
    # The next job doesn't get the number of one that was there.
    async with app.state.sessionmaker() as session:
        session.add(job := Job(added_by=mira, **BOATS, fingerprint="another"))
        await session.flush()
        assert job.id > (newest or 0)


@pytest.mark.db
async def test_the_demo_and_jobs_nobody_touched_stay_out(
    app: FastAPI, db: None, make_token: TokenFactory, client: httpx.AsyncClient
) -> None:
    async with app.state.sessionmaker() as session:
        await set_the_stage(session, TODAY)
        await session.commit()
        await welcome(session)
    someone = uuid.uuid4()
    await client.get("/me", headers=auth(make_token(someone)))
    copy = await copy_of(app)
    assert copy.people == 1
    assert str(someone).encode() in copy.files["app.profiles.csv"]
    assert str(DEMO_PERSON).encode() not in packed_plain(copy)
    assert next(part.rows for part in copy.parts if part.table == "jobs") == 0
    assert b"tick_secret" not in copy.files["app.internal_settings.csv"]


def packed_plain(copy: Copy) -> bytes:
    return b"".join(copy.files.values())


def test_what_stays_out_is_a_table_of_ours() -> None:
    assert {table.name for table in Base.metadata.sorted_tables} >= LEFT_OUT


@pytest.mark.db
async def test_who_can_sign_in_is_in_it_without_the_keys_to_links(
    app: FastAPI, sign_ins: uuid.UUID
) -> None:
    copy = await copy_of(app)
    users = copy.files["auth.users.csv"]
    assert str(sign_ins).encode() in users
    assert b"a-link-that-still-works" not in users
    async with app.state.sessionmaker() as session:
        await rehearse(session, copy)
        await session.execute(text("delete from auth.users"))
        await session.commit()
    await empty(app)
    async with app.state.sessionmaker() as session:
        await put_back(session, copy)
        rows = await session.execute(text("select id, email, recovery_token from auth.users"))
        assert [tuple(row) for row in rows] == [(sign_ins, "mira@example.com", "")]


@pytest.fixture
async def sign_ins(app: FastAPI, db: None) -> AsyncIterator[uuid.UUID]:
    user = uuid.uuid4()
    async with app.state.engine.begin() as connection:
        await connection.execute(text("create schema auth"))
        await connection.execute(
            text(
                "create table auth.users (id uuid primary key, email text, recovery_token text, "
                "phone text, confirmed_at text generated always as (email || phone) stored)"
            )
        )
        await connection.execute(
            text("insert into auth.users values (:id, 'mira@example.com', :link, null)"),
            {"id": user, "link": "a-link-that-still-works"},
        )
    yield user
    async with app.state.engine.begin() as connection:
        await connection.execute(text("drop schema auth cascade"))


@pytest.mark.db
async def test_a_copy_only_goes_into_an_empty_database_at_the_same_migration(
    app: FastAPI, mira: uuid.UUID
) -> None:
    copy = await copy_of(app)
    async with app.state.sessionmaker() as session:
        with pytest.raises(CannotRestore, match="people in this database"):
            await put_back(session, copy)
        with pytest.raises(CannotRestore, match="alembic upgrade 0001"):
            await put_back(session, replace(copy, revision="0001"))
    assert (await about(app, mira))["applications"]


@pytest.mark.db
async def test_a_copy_that_is_not_right_is_noticed(app: FastAPI, mira: uuid.UUID) -> None:
    copy = await copy_of(app)
    short = {**copy.files, "app.profiles.csv": copy.files["app.profiles.csv"][:-9]}
    with pytest.raises(CannotRestore, match=r"profiles\.csv isn't as it was"):
        unpacked(packed(replace(copy, files=short)))
    strange = replace(copy.parts[0], table='x"; drop table app.jobs; --')
    with pytest.raises(CannotRestore, match="can't be one of ours"):
        unpacked(packed(replace(copy, parts=[strange])))
    for nonsense in (b"", b"not a tar", packed(copy)[:500]):
        with pytest.raises(CannotRestore, match="isn't a copy"):
            unpacked(nonsense)
    # The same table with a rule broken. What the row says stays out of the message.
    letters = next(part for part in copy.parts if part.table == "application_texts")
    other = copy.files[letters.file].replace(b",letter,", b",,", 1)
    with pytest.raises(CannotRestore) as failed:
        async with app.state.sessionmaker() as session:
            await rehearse(session, replace(copy, files={**copy.files, letters.file: other}))
    assert str(failed.value) == (
        "app.application_texts.csv doesn't go in: NotNullViolationError, kind."
    )


# Week by week


async def tick(
    app: FastAPI,
    settings: Settings,
) -> Any:
    return await run_tick(app.state.sessionmaker, settings=settings, request_token="short-lived")


@pytest.mark.db
async def test_the_scheduler_makes_one_each_week(
    app: FastAPI, mira: uuid.UUID, blob: Blob, backed_up: Settings
) -> None:
    blob.add("copies/landswell-old.tar.gz.age", timedelta(weeks=6))
    blob.add("copies/landswell-recent.tar.gz.age", timedelta(weeks=4))
    blob.add(f"gone/{uuid.uuid4()}", timedelta(weeks=6))
    summary = await tick(app, backed_up)
    assert summary.errors == []
    await tick(app, backed_up)

    recent, new = sorted(blob.files, key=lambda path: blob.at[path])
    assert recent == "copies/landswell-recent.tar.gz.age"
    assert new.startswith(f"copies/landswell-{datetime.now(UTC):%Y}-")
    assert unpacked(unlock(blob.files[new], PASSWORD)).people == 1
    put = next(request for request in blob.asked if request.method == "PUT")
    assert put.headers["Authorization"] == "Bearer short-lived"
    assert put.headers["x-vercel-blob-store-id"] == "St0re"
    assert put.headers["x-vercel-blob-access"] == "private"
    async with app.state.sessionmaker() as session:
        last = await weekly.last_copy(session)
        assert last is not None
        assert (last.people, last.size) == (1, len(blob.files[new]))
        assert await find_trouble(session, datetime.now(UTC) + timedelta(days=8)) == []
        found = await find_trouble(session, datetime.now(UTC) + timedelta(days=10))
    assert [each.title for each in found] == ["There's no new copy of the database"]


@pytest.mark.db
async def test_without_a_store_there_is_no_copy_and_no_fuss(
    app: FastAPI, db: None, settings: Settings
) -> None:
    summary = await tick(app, settings)
    assert (summary.done, summary.errors) == (0, [])


@pytest.mark.db
async def test_a_store_that_is_down_is_tried_again(
    app: FastAPI, mira: uuid.UUID, blob: Blob, backed_up: Settings
) -> None:
    blob.down = True
    summary = await tick(app, backed_up)
    assert summary.retrying == 1
    assert "The weekly copy didn't work: GET got 503" in summary.errors[0]
    async with app.state.sessionmaker() as session:
        task = await session.scalar(select(Task).where(Task.kind == weekly.WEEKLY_COPY))
        assert task is not None
        assert task.status == "queued"
        assert await weekly.last_copy(session) is None


@pytest.mark.db
async def test_a_deleted_account_does_not_come_back_with_a_copy(
    app: FastAPI,
    mira: uuid.UUID,
    blob: Blob,
    backed_up: Settings,
    make_token: TokenFactory,
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    leaver = uuid.uuid4()
    headers = {**auth(make_token(leaver)), VERCEL_SAYS: "short-lived"}
    await client.get("/me", headers=headers)
    await tick(app, backed_up)
    monkeypatch.setitem(app.state._state, "settings", backed_up)
    assert (await client.delete("/me", headers=headers)).status_code == 204
    assert f"gone/{leaver}" in blob.files

    await empty(app)
    monkeypatch.setenv("VERCEL_OIDC_TOKEN", "from vercel env pull")
    opened = await restore(backed_up, None, look=True)
    assert opened.people == 2
    async with app.state.sessionmaker() as session:
        assert (await session.scalars(select(Profile.user_id))).all() == []
    await restore(backed_up, None, look=False)
    async with app.state.sessionmaker() as session:
        assert (await session.scalars(select(Profile.user_id))).all() == [mira]


@pytest.mark.db
async def test_a_downloaded_copy_needs_no_store(
    app: FastAPI,
    mira: uuid.UUID,
    blob: Blob,
    backed_up: Settings,
    make_token: TokenFactory,
    client: httpx.AsyncClient,
    tmp_path: Path,
) -> None:
    leaver = uuid.uuid4()
    await client.get("/me", headers=auth(make_token(leaver)))
    await tick(app, backed_up)
    (path,) = (each for each in blob.files if each.startswith(COPIES))
    file = tmp_path / "copy.tar.gz.age"
    file.write_bytes(blob.files[path])

    await empty(app)
    alone = backed_up.model_copy(update={"blob_store_id": None})
    await restore(alone, file, look=False, gone=[leaver])
    async with app.state.sessionmaker() as session:
        assert (await session.scalars(select(Profile.user_id))).all() == [mira]


@pytest.mark.db
async def test_an_account_can_be_deleted_while_the_store_is_down(
    app: FastAPI,
    db: None,
    blob: Blob,
    backed_up: Settings,
    make_token: TokenFactory,
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    blob.down = True
    monkeypatch.setitem(app.state._state, "settings", backed_up)
    headers = auth(make_token(uuid.uuid4()))
    await client.get("/me", headers=headers)
    assert (await client.delete("/me", headers=headers)).status_code == 204


def test_the_store_takes_its_own_token_outside_vercel(settings: Settings) -> None:
    token = SecretStr("vercel_blob_rw_St0re_s3cret")
    CopyStore(settings.model_copy(update={"blob_read_write_token": token}))
    with pytest.raises(StoreError, match="no store"):
        CopyStore(settings.model_copy(update={"blob_store_id": "St0re"}))
    with pytest.raises(StoreError, match="no store"):
        CopyStore(settings, "short-lived")


def test_copies_open_after_the_password_has_changed(settings: Settings) -> None:
    made = lock(b"boats", settings.backup_passwords[0])
    better = settings.model_copy(update={"backup_password": SecretStr(PASSWORD)})
    assert weekly.open_copy(better, made) == b"boats"
    assert weekly.open_copy(better, lock(b"boats", PASSWORD)) == b"boats"
    with pytest.raises(CannotOpen, match="another password"):
        weekly.open_copy(better, lock(b"boats", "something else"))
