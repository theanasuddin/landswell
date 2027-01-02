"""Questions to a model on someone's own computer.

Our server can't reach that computer, but the page that's open on it can. So a question waits in the
database until that page comes for it, takes it to the model and brings back what it said. Nothing
has to be installed, and no door to the computer is opened for anyone else.

Questions and answers are locked while they wait, and gone as soon as the answer is read. The page
says every few seconds that it's still at it. When it's closed in the middle, somebody else takes
over soon.
"""

import asyncio
import json
import time
import uuid
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from urllib.parse import urlsplit

from sqlalchemy import Executable, Row, delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

from landswell.core.config import Settings
from landswell.core.sealing import seal, unseal
from landswell.db.models import ModelErrand

# What a page has to say when a question got nowhere.
Hindrance = Literal["not_running", "shut", "slow", "too_long"]

# A page that's open comes within a second or two.
PATIENCE = 12.0
# How long we go without a word from the page that took it. It speaks up every ten seconds or so.
SILENCE = 35.0
# After so long another page may take it. People load a page anew while something's being written.
LEFT = 20.0
# A page says that it has got a question right away. When it doesn't, it was closed while our answer
# was on the way, and another one may have it.
HANDED_OVER = 3.0
# The longest that one look for work lasts.
LOOK = 10.0
_PAUSE = 0.5
# Rows that nobody picked up again, because the server was stopped in between.
_LEFT_BEHIND = timedelta(minutes=5)


class NobodyThere(Exception):
    """No page took the question, or the one that did was closed."""


class TookTooLong(Exception):
    """The page is still at it, but we've stopped waiting."""


class Hindered(Exception):
    def __init__(self, why: Hindrance) -> None:
        super().__init__(why)
        self.why: Hindrance = why


@dataclass(frozen=True)
class Errand:
    """A question on its way, for the page that carries it."""

    id: uuid.UUID
    url: str
    headers: dict[str, str]
    # None for a look at what there is.
    body: dict[str, Any] | None
    seconds: float


@dataclass(frozen=True)
class Brought:
    status: int
    headers: dict[str, str]
    content: str


async def _do(line: AsyncConnection, statement: Executable) -> list[Row[Any]]:
    """Each in a transaction of its own, so that the pooler lends the connection to others while
    we wait. Keeping the line itself open saves saying hello every half second."""
    async with line.begin():
        result = await line.execute(statement)
        return list(result.all()) if result.returns_rows else []


@dataclass(frozen=True)
class Errands:
    """Sends questions to the computer of one person."""

    engine: AsyncEngine
    settings: Settings
    user_id: uuid.UUID

    @classmethod
    def by(cls, session: AsyncSession, settings: Settings, user_id: uuid.UUID) -> "Errands":
        assert isinstance(session.bind, AsyncEngine)
        return cls(session.bind, settings, user_id)

    async def send(
        self, url: str, headers: dict[str, str], body: dict[str, Any] | None, seconds: float
    ) -> Brought:
        """Raises NobodyThere, TookTooLong and Hindered."""
        now = datetime.now(UTC)
        question = json.dumps({"url": url, "headers": headers, "body": body, "seconds": seconds})
        errand = {
            "id": uuid.uuid4(),
            "user_id": self.user_id,
            "origin": origin_of(url),
            "sealed_question": seal(self.settings, question, self.user_id),
            "ends_at": now + timedelta(seconds=seconds),
        }
        async with self.engine.connect() as line:
            await _do(line, delete(ModelErrand).where(ModelErrand.ends_at < now - _LEFT_BEHIND))
            await _do(line, insert(ModelErrand).values(**errand))
            try:
                sealed = await _wait_for(line, errand["id"], seconds)
            finally:
                await _do(line, delete(ModelErrand).where(ModelErrand.id == errand["id"]))
        said = json.loads(unseal(self.settings, sealed, self.user_id))
        if why := said.get("hindered"):
            raise Hindered(why)
        return Brought(said["status"], said["headers"], said["content"])


async def _wait_for(line: AsyncConnection, errand_id: uuid.UUID, seconds: float) -> bytes:
    began = time.monotonic()
    look = select(ModelErrand.taken_at, ModelErrand.seen_at, ModelErrand.sealed_answer).where(
        ModelErrand.id == errand_id
    )
    while True:
        await asyncio.sleep(_PAUSE)
        row = next(iter(await _do(line, look)), None)
        waited = time.monotonic() - began
        if row is None:
            raise NobodyThere
        if row.sealed_answer is not None:
            return row.sealed_answer
        if row.seen_at:
            if _since(row.seen_at) > SILENCE:
                raise NobodyThere
        elif waited > PATIENCE and (row.taken_at is None or _since(row.taken_at) > HANDED_OVER):
            raise NobodyThere
        if waited > seconds:
            raise TookTooLong


def _since(moment: datetime) -> float:
    return (datetime.now(UTC) - moment).total_seconds()


def origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc.lower()}"


# For the page


async def look_for_work(
    engine: AsyncEngine,
    settings: Settings,
    user_id: uuid.UUID,
    origins: Collection[str],
    *,
    working: Collection[uuid.UUID] = (),
    seconds: float = LOOK,
    is_gone: Callable[[], Awaitable[bool]] | None = None,
) -> list[Errand]:
    """The questions for programs that this page can reach. Waits a while for the first one.
    `working` are those that it's still at, and `is_gone` says whether it has been closed."""
    theirs = ModelErrand.user_id == user_id
    now = datetime.now(UTC)
    ends = time.monotonic() + seconds
    async with engine.connect() as line:
        if working:
            still = theirs & ModelErrand.id.in_(working) & ModelErrand.sealed_answer.is_(None)
            await _do(line, update(ModelErrand).where(still).values(seen_at=now))
        nobody = or_(
            ModelErrand.taken_at.is_(None),
            ModelErrand.seen_at < func.now() - timedelta(seconds=LEFT),
            ModelErrand.seen_at.is_(None)
            & (ModelErrand.taken_at < func.now() - timedelta(seconds=HANDED_OVER)),
        )
        waiting = (
            select(ModelErrand.id)
            .where(
                theirs,
                nobody,
                ModelErrand.sealed_answer.is_(None),
                ModelErrand.origin.in_(origins),
                ModelErrand.ends_at > now,
            )
            .with_for_update(skip_locked=True)
        )
        while not (is_gone and await is_gone()):
            take = (
                update(ModelErrand)
                .where(ModelErrand.id.in_(waiting))
                .values(taken_at=func.now(), seen_at=None)
                .returning(ModelErrand.id, ModelErrand.sealed_question)
            )
            if rows := await _do(line, take):
                return [_opened(settings, user_id, *row) for row in rows]
            if time.monotonic() > ends:
                break
            await asyncio.sleep(_PAUSE)
    return []


def _opened(settings: Settings, user_id: uuid.UUID, errand_id: uuid.UUID, sealed: bytes) -> Errand:
    said = json.loads(unseal(settings, sealed, user_id))
    return Errand(errand_id, said["url"], said["headers"], said["body"], said["seconds"])


async def bring(
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    errand_id: uuid.UUID,
    answer: Brought | Hindrance,
) -> bool:
    """Whether anybody still waits for it. Commits."""
    said = (
        {"hindered": answer}
        if isinstance(answer, str)
        else {"status": answer.status, "headers": answer.headers, "content": answer.content}
    )
    done = await session.scalar(
        update(ModelErrand)
        .where(
            ModelErrand.id == errand_id,
            ModelErrand.user_id == user_id,
            ModelErrand.sealed_answer.is_(None),
        )
        .values(sealed_answer=seal(settings, json.dumps(said), user_id))
        .returning(ModelErrand.id)
    )
    await session.commit()
    return done is not None
