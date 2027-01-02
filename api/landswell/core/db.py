"""Database engine and per-request sessions.

The API runs as serverless functions, so we keep no connection pool of our own. Supabase's
pooler (Supavisor) does the pooling. Its transaction mode can't use prepared statements, so
we switch asyncpg's statement cache off and give each statement a unique name.
"""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

import asyncpg
from fastapi import Depends, Request
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

# Longer than a pooler ever takes, and shorter than anyone waits for a page.
CONNECT_SECONDS = 15


class DatabaseGone(Exception):
    """Nobody answers at the database's address, or it takes no one in."""


async def _connect(*args: Any, **kwargs: Any) -> Any:
    try:
        return await asyncpg.connect(*args, timeout=CONNECT_SECONDS, **kwargs)
    except (
        OSError,
        TimeoutError,
        asyncpg.PostgresConnectionError,
        asyncpg.InterfaceError,
        asyncpg.InsufficientResourcesError,
        asyncpg.OperatorInterventionError,
    ) as exc:
        raise DatabaseGone(f"{type(exc).__name__}: {exc}") from exc


def is_gone(problem: BaseException) -> bool:
    """Whether the database is what's missing, from the start or in the middle of something."""
    return isinstance(problem, DatabaseGone) or (
        isinstance(problem, DBAPIError) and problem.connection_invalidated
    )


def create_engine(database_url: str) -> AsyncEngine:
    url = make_url(database_url)
    url = url.update_query_dict({"prepared_statement_cache_size": "0"})
    return create_async_engine(
        url,
        poolclass=NullPool,
        # An error names the query, and what was in it is people's CVs and letters.
        hide_parameters=True,
        connect_args={
            "async_creator_fn": _connect,
            "statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid.uuid4()}__",
            "server_settings": {"application_name": "landswell-api"},
        },
    )


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def on_one_connection(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """A session that keeps its connection until the end. An ordinary one gives it back with every
    commit, and without a pool of our own that means a new one each time. For work that commits
    often, such as a run of the scheduler."""
    engine: AsyncEngine = sessionmaker.kw["bind"]
    async with engine.connect() as connection, sessionmaker(bind=connection) as session:
        yield session


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    sessionmaker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with sessionmaker() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
