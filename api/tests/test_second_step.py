"""The second step at sign-in, signing out everywhere, and who hears about it."""

import re
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text

from landswell.account.second_step import tell_of_changes
from landswell.core.auth import Standings
from landswell.core.config import Settings
from landswell.core.limits import Limiter
from landswell.db.models import Email, SecondStep
from landswell.emails.goodbye import say_goodbye, write_goodbye
from landswell.emails.page import as_plain
from tests.conftest import TokenFactory, auth
from tests.mail_server import mail_server

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]


class Supabase:
    """The three of its tables that we look at."""

    def __init__(self, app: FastAPI) -> None:
        self.app = app

    async def run(self, *statements: str, **values: object) -> None:
        async with self.app.state.engine.begin() as connection:
            for statement in statements:
                await connection.execute(text(statement), values)

    async def sign_in(self, who: uuid.UUID) -> uuid.UUID:
        session_id = uuid.uuid4()
        await self.run(
            "insert into auth.users values (:who) on conflict do nothing",
            "insert into auth.sessions values (:session_id, :who)",
            who=who, session_id=session_id,
        )  # fmt: skip
        return session_id

    async def add_phone(self, who: uuid.UUID, status: str = "verified") -> None:
        await self.run(
            "insert into auth.mfa_factors values (:id, :who, :status)",
            id=uuid.uuid4(), who=who, status=status,
        )  # fmt: skip

    async def sessions_of(self, who: uuid.UUID) -> set[uuid.UUID]:
        async with self.app.state.sessionmaker() as session:
            rows = text("select id from auth.sessions where user_id = :who")
            return set(await session.scalars(rows, {"who": who}))


@pytest.fixture
async def supabase(
    app: FastAPI, db: None, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Supabase]:
    there = Supabase(app)
    # Nothing is remembered from one request to the next, except where a test wants that.
    monkeypatch.setitem(app.state._state, "standings", Standings(seconds=-1))
    await there.run(
        "create schema auth",
        "create table auth.users (id uuid primary key)",
        "create table auth.sessions (id uuid primary key, user_id uuid)",
        "create table auth.mfa_factors (id uuid primary key, user_id uuid, status text)",
    )
    yield there
    await there.run("drop schema auth cascade")


async def _status(client: httpx.AsyncClient, token: str) -> tuple[int, str]:
    response = await client.get("/me", headers=auth(token))
    return response.status_code, response.json().get("error", {}).get("code", "")


async def test_a_link_alone_is_not_enough(
    client: httpx.AsyncClient, make_token: TokenFactory, supabase: Supabase
) -> None:
    who = uuid.uuid4()
    session_id = str(await supabase.sign_in(who))
    with_link = make_token(who, session_id=session_id, aal="aal1")
    with_code = make_token(who, session_id=session_id, aal="aal2")
    assert await _status(client, with_link) == (200, "")
    # Someone who has only scanned the picture, and not typed a code yet, could be locked out.
    await supabase.add_phone(who, status="unverified")
    assert await _status(client, with_link) == (200, "")
    await supabase.add_phone(who)
    assert await _status(client, with_link) == (403, "second_step")
    assert await _status(client, make_token(who, session_id=session_id)) == (403, "second_step")
    assert await _status(client, with_code) == (200, "")
    # It's nobody else's business.
    other = uuid.uuid4()
    other_session = str(await supabase.sign_in(other))
    assert await _status(client, make_token(other, session_id=other_session)) == (200, "")


async def test_signing_out_elsewhere_counts_here(
    client: httpx.AsyncClient, app: FastAPI, make_token: TokenFactory, supabase: Supabase
) -> None:
    who = uuid.uuid4()
    laptop, phone = [await supabase.sign_in(who) for _ in range(2)]
    tokens = [make_token(who, session_id=str(each)) for each in (laptop, phone)]
    assert [await _status(client, token) for token in tokens] == [(200, "")] * 2
    await supabase.run("delete from auth.sessions where id = :id", id=laptop)
    assert [await _status(client, token) for token in tokens] == [(401, "signed_out"), (200, "")]
    assert await _status(client, make_token(who, session_id="boats")) == (401, "session_expired")


async def test_it_asks_once_a_minute(
    client: httpx.AsyncClient,
    app: FastAPI,
    make_token: TokenFactory,
    supabase: Supabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 1_000.0
    standings = Standings(clock=lambda: now)
    monkeypatch.setitem(app.state._state, "standings", standings)
    who = uuid.uuid4()
    session_id = await supabase.sign_in(who)
    token = make_token(who, session_id=str(session_id))
    assert await _status(client, token) == (200, "")
    await supabase.run("delete from auth.sessions")
    now += 59
    assert await _status(client, token) == (200, "")
    now += 2
    assert await _status(client, token) == (401, "signed_out")


async def test_the_spare_code(
    client: httpx.AsyncClient,
    app: FastAPI,
    make_token: TokenFactory,
    supabase: Supabase,
) -> None:
    who = uuid.uuid4()
    here, elsewhere = [await supabase.sign_in(who) for _ in range(2)]
    with_link = auth(make_token(who, session_id=str(here), aal="aal1"))
    with_code = auth(make_token(who, session_id=str(here), aal="aal2"))
    # Without a second step there's nothing to spare.
    assert (await client.post("/me/second-step/spare", headers=with_link)).status_code == 409
    await supabase.add_phone(who)
    assert (await client.post("/me/second-step/spare", headers=with_link)).status_code == 403
    first, code = [
        (await client.post("/me/second-step/spare", headers=with_code)).json()["code"]
        for _ in range(2)
    ]
    assert re.fullmatch(r"([2-9A-HJKMNP-Z]{4}-){3}[2-9A-HJKMNP-Z]{4}", code) and first != code
    assert (await client.get("/me/second-step", headers=with_code)).json()["spare_made_at"]
    exported = (await client.get("/me/export", headers=with_code)).json()
    assert set(exported["second_steps"][0]) == {"spare_made_at", "told_at"}

    for wrong in (first, "boats", code[:-1]):
        answer = await client.post("/me/second-step/lost", headers=with_link, json={"code": wrong})
        assert (answer.status_code, answer.json()["error"]["code"]) == (422, "wrong_code")
    typed = {"code": f" {code.lower().replace('-', ' ')} "}
    assert (
        await client.post("/me/second-step/lost", headers=with_link, json=typed)
    ).status_code == 204
    # They're in with the link alone, and whoever has the phone is out.
    assert (await client.get("/me", headers=with_link)).status_code == 200
    assert await supabase.sessions_of(who) == {here}
    assert elsewhere != here
    again = await client.post("/me/second-step/lost", headers=with_link, json=typed)
    assert again.status_code == 422
    async with app.state.sessionmaker() as session:
        email = (await session.scalars(select(Email).where(Email.kind == "account"))).one()
    assert email.subject == "Signing in to Landswell takes one step again"
    assert "used your spare code" in email.plain


async def test_nobody_gets_to_guess(
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    supabase: Supabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("landswell.api.second_step._tries", Limiter(2, 3600))
    who = uuid.uuid4()
    headers = auth(make_token(who, session_id=str(await supabase.sign_in(who))))
    codes = [
        (
            await client.post("/me/second-step/lost", headers=headers, json={"code": "A" * 16})
        ).status_code
        for _ in range(3)
    ]
    assert codes == [422, 422, 429]


async def test_they_hear_when_it_changes(
    client: httpx.AsyncClient,
    app: FastAPI,
    settings: Settings,
    make_token: TokenFactory,
    supabase: Supabase,
) -> None:
    who, stranger = uuid.uuid4(), uuid.uuid4()
    session_id = await supabase.sign_in(who)
    token = make_token(who, session_id=str(session_id), aal="aal2")
    assert await _status(client, token) == (200, "")

    async def tell() -> list[str]:
        async with app.state.sessionmaker() as session:
            await tell_of_changes(session, settings)
            emails = await session.scalars(
                select(Email).where(Email.kind == "account").order_by(Email.created_at)
            )
            said = [email.subject for email in emails]
            await session.commit()
            return said

    await supabase.add_phone(who, status="unverified")
    # Who has never been here has no address here either.
    await supabase.add_phone(stranger)
    assert await tell() == []
    await supabase.run("update auth.mfa_factors set status = 'verified'")
    how = ("two steps now", "one step again")
    on, off = [f"Signing in to Landswell takes {each}" for each in how]
    assert await tell() == [on]
    # A second phone is no news, and a new spare code isn't either.
    await supabase.add_phone(who)
    await client.post("/me/second-step/spare", headers=auth(token))
    assert await tell() == [on]
    await supabase.run("delete from auth.mfa_factors")
    assert await tell() == [on, off]
    async with app.state.sessionmaker() as session:
        assert await session.get(SecondStep, who) is None
    assert await tell() == [on, off]


async def test_without_supabase_there_is_nothing_to_tell(app: FastAPI, settings: Settings) -> None:
    async with app.state.sessionmaker() as session:
        assert await tell_of_changes(session, settings) == 0


async def test_the_last_email(settings: Settings) -> None:
    assert "copies" not in as_plain(write_goodbye(settings))
    backs_up = settings.model_copy(update={"blob_store_id": "store_boats"})
    assert "up to 5 weeks more" in as_plain(write_goodbye(backs_up))
    async with mail_server() as server:
        sends = server.settings(settings)
        await say_goodbye(sends, "mira@example.com")
        await say_goodbye(sends, None)
    assert [str(each["Subject"]) for each in server.got] == ["Your Landswell account is deleted"]
    # Nobody there. The account is gone either way.
    await say_goodbye(sends, "mira@example.com")
