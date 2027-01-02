"""What goes into a copy, and how it comes back out.

A copy is a tar.gz with one CSV file for each table and a list of what's in it. Postgres writes
those files itself and reads them back, so nothing is lost on the way through Python, and someone
with nothing but psql could load them too.

It goes by the tables themselves, like `account/export.py`. So a new table is in the copy without
anyone having to think of it, and what stays out is named here.
"""

import hashlib
import io
import json
import re
import tarfile
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, cast

import asyncpg
from sqlalchemy import (
    ColumnElement,
    Select,
    Table,
    TableClause,
    and_,
    column,
    delete,
    func,
    literal,
    or_,
    select,
    table,
    text,
    true,
    union,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.account.export import OWNERS
from landswell.db.models import (
    SCHEMA,
    AgentRun,
    AgentStep,
    Base,
    DemoVisitor,
    InternalSetting,
    Job,
    Profile,
)
from landswell.demo import DEMO_PERSON

LEFT_OUT = {
    # Worked out from the rest, and the scheduler does it again.
    "job_vectors",
    "match_profiles",
    "matches",
    "match_explanations",
    # What's waiting to be done and what was asked of the models today.
    "tasks",
    "model_calls",
    "model_errands",
    # Whoever gets their account back from a copy lets their assistants in again.
    "assistant_apps",
    "assistants",
    "assistant_keys",
    # How well everything ran, which says nothing about anyone.
    "service_days",
    # The demo makes itself again.
    "demo_visitors",
    "demo_runs",
}

# Supabase's own tables of who can sign in. The keys to links it has sent stay out.
AUTH = "auth"
SIGN_INS = {"users": "id", "identities": "user_id"}
_KEYS = {
    "encrypted_password",
    "confirmation_token",
    "recovery_token",
    "email_change_token_new",
    "email_change_token_current",
    "phone_change_token",
    "reauthentication_token",
}
# Who may start the scheduler. A new database makes its own.
OWN_SETTING = "tick_secret"

_LIST = "copy.json"
_NAME = re.compile(r"[a-z][a-z0-9_]*")
_REVISION = select(column("version_num")).select_from(table("alembic_version", schema=SCHEMA))


class CannotRestore(Exception):
    """The message says why, and what would help."""


@dataclass(frozen=True)
class Part:
    """One table in a copy."""

    schema: str
    table: str
    columns: list[str]
    # So that the same rows always make the same file.
    sorted_by: list[str]
    rows: int
    sha256: str

    @property
    def file(self) -> str:
        return f"{self.schema}.{self.table}.csv"


@dataclass(frozen=True)
class Copy:
    made_at: datetime
    # Which migration the database was at.
    revision: str
    parts: list[Part]
    # Where the numbering of rows had got to. Steps of the agent mention jobs by number, and a new
    # job mustn't get the number of one that isn't there any more.
    numbers: dict[str, int]
    files: dict[str, bytes]

    @property
    def people(self) -> int:
        return next((part.rows for part in self.parts if part.table == "profiles"), 0)

    @property
    def rows(self) -> int:
        return sum(part.rows for part in self.parts)


async def take(session: AsyncSession) -> Copy:
    """Everything as it was at one moment, also when somebody saves something meanwhile. The
    session has to be a fresh one, because this begins with what it may do."""
    await session.execute(text("set transaction isolation level repeatable read, read only"))
    made_at = datetime.now(UTC)
    connection = await _driver(session)
    revision = await session.scalar(_REVISION)
    parts: list[Part] = []
    files: dict[str, bytes] = {}
    for query in [*await _sign_ins(session), *_our_tables()]:
        where = cast(TableClause, query.get_final_froms()[0])
        rows, data = await _read(connection, query)
        part = Part(
            schema=where.schema or "",
            table=where.name,
            columns=[each.name for each in query.selected_columns],
            sorted_by=[each.name for each in where.primary_key] or ["id"],
            rows=rows,
            sha256=hashlib.sha256(data).hexdigest(),
        )
        parts.append(part)
        files[part.file] = data
    found = await session.execute(
        text(
            "select sequencename, last_value from pg_sequences "
            "where schemaname = :schema and last_value is not null"
        ),
        {"schema": SCHEMA},
    )
    numbers = {name: int(last) for name, last in found}
    await session.rollback()
    return Copy(made_at, revision or "", parts, numbers, files)


def packed(copy: Copy) -> bytes:
    about = {
        "what": "A copy of Landswell's database, see docs/deploy.md",
        "made_at": copy.made_at.isoformat(),
        "revision": copy.revision,
        "parts": [asdict(part) for part in copy.parts],
        "numbers": copy.numbers,
    }
    whole = io.BytesIO()
    with tarfile.open(fileobj=whole, mode="w:gz") as tar:
        for name, data in {_LIST: json.dumps(about, indent=1).encode(), **copy.files}.items():
            entry = tarfile.TarInfo(name)
            entry.size, entry.mtime, entry.mode = len(data), int(copy.made_at.timestamp()), 0o600
            tar.addfile(entry, io.BytesIO(data))
    return whole.getvalue()


def unpacked(data: bytes) -> Copy:
    """Raises CannotRestore when something in it isn't as it was."""
    files: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            for entry in tar:
                if (file := tar.extractfile(entry)) is not None:
                    files[entry.name] = file.read()
        about = json.loads(files.pop(_LIST))
        parts = [Part(**part) for part in about["parts"]]
        made_at = datetime.fromisoformat(about["made_at"])
        copy = Copy(made_at, about["revision"], parts, about["numbers"], files)
    except (tarfile.TarError, EOFError, OSError, KeyError, TypeError, ValueError) as exc:
        raise CannotRestore("This isn't a copy of Landswell's database.") from exc
    for part in copy.parts:
        if not all(map(_NAME.fullmatch, [part.schema, part.table, *part.columns, *part.sorted_by])):
            raise CannotRestore("There's a table in it that can't be one of ours.")
        if hashlib.sha256(files.get(part.file, b"")).hexdigest() != part.sha256:
            raise CannotRestore(f"{part.file} isn't as it was when the copy was made.")
    return copy


async def rehearse(session: AsyncSession, copy: Copy) -> None:
    """Load a copy into tables of its own, and see that the very same comes out again. Raises
    CannotRestore. The tables are gone afterwards, whatever happens."""
    connection = await _driver(session)
    try:
        for part in copy.parts:
            stage = table(
                f"again_{part.schema}_{part.table}",
                *(column(name) for name in part.columns),
                schema="pg_temp",
            )
            # The same columns with the same rules, and nothing that points to another table.
            await session.execute(
                text(
                    f"create temp table {stage.name} "
                    f"(like {part.schema}.{part.table} "
                    "including defaults including generated) on commit drop"
                )
            )
            await _load(connection, copy, part, stage)
            again = select(*stage.c).order_by(*(stage.c[name] for name in part.sorted_by))
            _, data = await _read(connection, again)
            if hashlib.sha256(data).hexdigest() != part.sha256:
                raise CannotRestore(f"{part.file} came back different.")
    finally:
        await session.rollback()


async def put_back(session: AsyncSession, copy: Copy) -> None:
    """Load a copy into a database that has its tables and no people yet. Commits. Raises
    CannotRestore."""
    revision = await session.scalar(_REVISION)
    if revision != copy.revision:
        raise CannotRestore(
            f"The copy is from migration {copy.revision}, and this database is at {revision}. "
            f"Take an empty one, run `alembic upgrade {copy.revision}` there, and "
            "`alembic upgrade head` once the copy is in."
        )
    if await session.scalar(select(func.count()).select_from(Profile).where(_has_an_account())):
        raise CannotRestore("There are people in this database already. Take an empty one.")
    # What the migrations and the scheduler have put there by themselves.
    await session.execute(
        delete(InternalSetting).where(InternalSetting.key != OWN_SETTING),
    )
    for each in reversed(Base.metadata.sorted_tables):
        if each.name != InternalSetting.__tablename__:
            await session.execute(each.delete())
    connection = await _driver(session)
    for part in copy.parts:
        where = table(part.table, schema=part.schema)
        if part.schema == AUTH and not await _columns(session, part.table):
            # Not a database of Supabase's.
            continue
        if part.schema == AUTH:
            await session.execute(delete(where))
        elif f"{part.schema}.{part.table}" not in Base.metadata.tables:
            raise CannotRestore(f"This database has no table called {part.table}.")
        await _load(connection, copy, part, where)
    for name, last in copy.numbers.items():
        await session.execute(
            text("select setval(cast(:name as regclass), :last)"),
            {"name": f"{SCHEMA}.{name}", "last": last},
        )
    await session.commit()


# What to read


def _our_tables() -> list[Select[Any]]:
    """In an order in which they can be loaded: what others point to comes first."""
    return [
        select(*(each for each in one.c if each.computed is None))
        .where(_ours(one))
        .order_by(*one.primary_key)
        for one in Base.metadata.sorted_tables
        if one.name not in LEFT_OUT
    ]


def _ours(one: Table) -> ColumnElement[bool]:
    """Which rows of a table go into the copy: those of people with an account and what hangs on
    them, what everyone shares, and of the jobs only those that somebody did something with. The
    boards bring the others back."""
    if one is Job.__table__:
        return one.c.id.in_(_jobs_in_use())
    if one is InternalSetting.__table__:
        return one.c.key != OWN_SETTING
    owner = next((one.c[name] for name in OWNERS if name in one.c), None)
    if owner is not None:
        theirs = owner.in_(_people())
        return or_(theirs, owner.is_(None)) if owner.nullable else theirs
    # It goes with what it's a part of, which is never empty: a CV for a job with its application,
    # and not with the version it may have started from. A job's page on a board goes with the job.
    wholes = (
        key.parent.in_(select(key.column).where(_ours(key.column.table)))
        for key in one.foreign_keys
        if not key.parent.nullable and key.column.table.name != "companies"
    )
    return and_(true(), *wholes)


def _people() -> Select[Any]:
    return select(Profile.user_id).where(_has_an_account()).correlate(None)


def _has_an_account() -> ColumnElement[bool]:
    return (Profile.user_id != DEMO_PERSON) & Profile.user_id.not_in(select(DemoVisitor.user_id))


def _jobs_in_use() -> Select[Any]:
    used = [
        select(one.c.job_id).where(one.c.user_id.in_(_people()))
        for one in Base.metadata.sorted_tables
        if one.name not in LEFT_OUT and "job_id" in one.c and "user_id" in one.c
    ]
    found = (
        select(func.unnest(AgentStep.jobs))
        .join(AgentRun, AgentRun.id == AgentStep.run_id)
        .where(AgentRun.user_id.in_(_people()))
    )
    added = select(Job.id).where(Job.added_by.in_(_people()))
    every = union(*used, found, added).subquery()
    return select(every.c[0])


async def _sign_ins(session: AsyncSession) -> list[Select[Any]]:
    """Without these nobody could sign in to what they had."""
    found: list[Select[Any]] = []
    for name, owner in SIGN_INS.items():
        if columns := await _columns(session, name):
            one = table(name, *map(column, columns), schema=AUTH)
            shown = [literal("").label(each) if each in _KEYS else one.c[each] for each in columns]
            demo = union(select(literal(DEMO_PERSON)), select(DemoVisitor.user_id))
            found.append(
                select(*shown).select_from(one).where(one.c[owner].not_in(demo)).order_by(one.c.id)
            )
    return found


async def _columns(session: AsyncSession, name: str) -> list[str]:
    """Those of one of Supabase's tables that can be written. Empty without Supabase."""
    found = text(
        "select column_name from information_schema.columns where table_schema = :schema "
        "and table_name = :name and is_generated = 'NEVER' order by ordinal_position"
    )
    return list(await session.scalars(found, {"schema": AUTH, "name": name}))


# Postgres' own way to write and read files


async def _driver(session: AsyncSession) -> asyncpg.Connection:
    """The connection below SQLAlchemy, in the transaction that the session is in."""
    await session.execute(text("select 1"))
    connection = await (await session.connection()).get_raw_connection()
    return cast(asyncpg.Connection, connection.driver_connection)


async def _read(connection: asyncpg.Connection, query: Select[Any]) -> tuple[int, bytes]:
    """How many rows, and the file with them."""
    dialect = cast(Callable[[], Any], postgresql.dialect)()
    written = query.compile(dialect=dialect, compile_kwargs={"literal_binds": True})
    read = cast(Callable[..., Awaitable[str]], connection.copy_from_query)
    file = io.BytesIO()
    # "COPY 12"
    said = await read(str(written), output=file, format="csv", header=True)
    return int(said.split()[-1]), file.getvalue()


async def _load(connection: asyncpg.Connection, copy: Copy, part: Part, where: TableClause) -> None:
    load = cast(Callable[..., Awaitable[str]], connection.copy_to_table)
    file = io.BytesIO(copy.files[part.file])
    try:
        await load(
            where.name,
            source=file,
            schema_name=where.schema,
            columns=part.columns,
            format="csv",
            header=True,
        )
    except asyncpg.PostgresError as exc:
        # Postgres quotes the row as well, and that may be somebody's letter. It's not for a log.
        where_to_look = getattr(exc, "column_name", None) or getattr(exc, "constraint_name", None)
        said = f"{type(exc).__name__}, {where_to_look or 'no column named'}"
        raise CannotRestore(f"{part.file} doesn't go in: {said}.") from None
