"""The weekly copy. The scheduler makes it, and once it's in the store, gets it back, opens it and
loads it into tables that vanish again. A copy that nobody has restored is only a hope.

Copies are kept for five weeks. So whatever somebody deletes is gone from the last copy by then. An
account that's deleted leaves its number beside the copies, and nothing else. When a copy is ever
put back, that account goes out of it again.
"""

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.backup.age import CannotOpen, lock, unlock
from landswell.backup.copies import CannotRestore, packed, rehearse, take, unpacked
from landswell.backup.store import CopyStore, Kept, StoreError
from landswell.core.config import Settings
from landswell.db.repositories import read_setting, write_setting
from landswell.tasks.errors import TaskError
from landswell.tasks.queue import enqueue

log = logging.getLogger(__name__)

WEEKLY_COPY = "weekly_copy"
KEPT_FOR = timedelta(weeks=5)
# One has to be missing for a good while before anyone hears about it.
LATE = timedelta(days=9)
COPIES, GONE = "copies/", "gone/"
_LAST = "last_copy"


@dataclass(frozen=True)
class LastCopy:
    made_at: datetime
    size: int
    people: int
    rows: int


async def queue_copy(session: AsyncSession, now: datetime | None = None) -> bool:
    """One for each week, in the night to Monday in Europe."""
    key = f"{WEEKLY_COPY}:{now or datetime.now(UTC):%G-W%V}"
    return await enqueue(session, WEEKLY_COPY, {}, idempotency_key=key)


async def make_copy(
    sessions: async_sessionmaker[AsyncSession], settings: Settings, request_token: str | None
) -> LastCopy:
    """Commits. Raises TaskError."""
    try:
        store = CopyStore(settings, request_token)
        await _clear_out(store)
        async with sessions() as session:
            copy = await take(session)
        locked = await asyncio.to_thread(lock, packed(copy), _password(settings))
        path = f"{COPIES}landswell-{copy.made_at:%Y-%m-%d-%H%M}.tar.gz.age"
        await store.put(path, locked)
        again = unpacked(await asyncio.to_thread(open_copy, settings, await store.read(path)))
        async with sessions() as session:
            await rehearse(session, again)
    except (StoreError, CannotOpen, CannotRestore) as exc:
        raise TaskError(f"The weekly copy didn't work: {exc}") from exc
    last = LastCopy(copy.made_at, len(locked), copy.people, copy.rows)
    async with sessions() as session:
        said = {"made_at": last.made_at.isoformat(), "size": last.size}
        await write_setting(
            session, _LAST, json.dumps({**said, "people": last.people, "rows": last.rows})
        )
        await session.commit()
    return last


async def last_copy(session: AsyncSession) -> LastCopy | None:
    """The last one that could be put back."""
    said = json.loads(await read_setting(session, _LAST) or "null")
    return said and LastCopy(**{**said, "made_at": datetime.fromisoformat(said["made_at"])})


async def remember_gone(settings: Settings, request_token: str | None, user_id: uuid.UUID) -> None:
    """An account was deleted, so no copy may bring it back. It's gone here either way."""
    if settings.can_back_up:
        try:
            await CopyStore(settings, request_token).put(f"{GONE}{user_id}", b"gone")
        except StoreError as exc:
            log.error("Could not note beside the copies that an account is gone: %s", exc)


async def gone_since(store: CopyStore) -> list[uuid.UUID]:
    return [uuid.UUID(each.path.removeprefix(GONE)) for each in await store.all(GONE)]


def open_copy(settings: Settings, locked: bytes) -> bytes:
    """With whichever of our passwords fits. Raises CannotOpen."""
    passwords = settings.backup_passwords
    for number, password in enumerate(passwords, start=1):
        try:
            return unlock(locked, password)
        except CannotOpen:
            if number == len(passwords):
                raise
    raise CannotOpen("There's no password for the copies.")


def _password(settings: Settings) -> str:
    passwords = settings.backup_passwords
    if not passwords:
        raise CannotOpen("There's no password for the copies.")
    return passwords[0]


async def _clear_out(store: CopyStore) -> None:
    """Before the new one, so old ones go in time also when that doesn't work out."""
    until = datetime.now(UTC) - KEPT_FOR
    kept: list[Kept] = [*await store.all(COPIES), *await store.all(GONE)]
    await store.delete(*(each.path for each in kept if each.at < until))
