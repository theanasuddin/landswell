"""The accounts that people have connected, anywhere but at OpenRouter, and their own servers."""

import uuid

from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.core.sealing import CannotOpen, seal, unseal
from landswell.db.models import ModelConnection
from landswell.llm.errands import Errands
from landswell.llm.formats import Speaks
from landswell.llm.places import Place, is_here

MOST = 10


class TooMany(Exception):
    """They have as many as anyone needs."""


async def connections_of(session: AsyncSession, user_id: uuid.UUID) -> list[ModelConnection]:
    """The oldest first."""
    found = await session.scalars(
        select(ModelConnection)
        .where(ModelConnection.user_id == user_id)
        .order_by(ModelConnection.connected_at, ModelConnection.id)
    )
    return list(found)


async def find(
    session: AsyncSession, user_id: uuid.UUID, connection_id: uuid.UUID
) -> ModelConnection | None:
    row = await session.get(ModelConnection, connection_id)
    return row if row and row.user_id == user_id else None


async def add(session: AsyncSession, row: ModelConnection) -> None:
    """Commits. Raises TooMany."""
    there = await session.scalar(select(func.count()).where(ModelConnection.user_id == row.user_id))
    if (there or 0) >= MOST:
        raise TooMany
    session.add(row)
    await session.commit()


def lock(settings: Settings, key: SecretStr | None, user_id: uuid.UUID) -> bytes | None:
    return seal(settings, key.get_secret_value(), user_id) if key else None


def place_of(session: AsyncSession, settings: Settings, row: ModelConnection) -> Place | None:
    """Where to ask. None when the key was locked with a secret that the server no longer has."""
    key: SecretStr | None = None
    if row.sealed_key is not None:
        try:
            key = SecretStr(unseal(settings, row.sealed_key, row.user_id))
        except CannotOpen:
            return None
    speaks: Speaks = row.speaks  # type: ignore[assignment]
    errands = Errands.by(session, settings, row.user_id) if is_here(row.address) else None
    return Place(row.id, row.name, row.address, speaks, key, row.header, errands)
