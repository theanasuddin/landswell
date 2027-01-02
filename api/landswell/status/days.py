"""What the last weeks were like. Every ten minutes the scheduler looks around and writes down, for
each part and day, how often it looked and how often that part worked.

The scheduler can't write down that it wasn't there. For its own days we know how often it should
have looked.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import ServiceDay
from landswell.status.parts import NAMES, Key, Part, look

EVERY = timedelta(minutes=10)
SHOWN = 30
KEPT_FOR = timedelta(days=90)
DAY = timedelta(days=1)


@dataclass(frozen=True)
class Day:
    day: date
    # How much of the time it worked. None when nobody looked.
    share: float | None


@dataclass(frozen=True)
class Standing:
    part: Part
    days: Sequence[Day]
    # Since when it's out, as far as we know.
    since: datetime | None


async def look_around(
    session: AsyncSession,
    settings: Settings,
    client: httpx.AsyncClient,
    now: datetime | None = None,
) -> int:
    """Write down how everything is, once every ten minutes. Returns how many parts there are. The
    caller commits."""
    now = now or datetime.now(UTC)
    # Once in every ten minutes of the clock, so that a slow round doesn't move the next ones.
    begins = now - (now - datetime.combine(now.date(), time(), UTC)) % EVERY
    last = await session.scalar(select(func.max(ServiceDay.looked_at)))
    if last and last >= begins:
        return 0
    signs_in = await _signs_in(client, settings)
    parts = {part.key: part.state != "out" for part in await look(session, settings, now)}
    # Whoever writes this down is there.
    parts |= {"scheduler": True, "sign_in": signs_in}
    for key, works in parts.items():
        row = insert(ServiceDay).values(
            part=key, day=now.date(), looked=1, worked=int(works), first_at=now, looked_at=now,
            worked_at=now if works else None,
        )  # fmt: skip
        again = {
            "looked": ServiceDay.looked + 1,
            "worked": ServiceDay.worked + row.excluded.worked,
            "looked_at": now,
            "worked_at": func.coalesce(row.excluded.worked_at, ServiceDay.worked_at),
        }
        await session.execute(
            row.on_conflict_do_update(
                index_elements=["part", "day"], set_=again, where=ServiceDay.looked_at < begins
            )
        )
    await session.execute(delete(ServiceDay).where(ServiceDay.day < now.date() - KEPT_FOR))
    return len(parts)


async def _signs_in(client: httpx.AsyncClient, settings: Settings) -> bool:
    """Whether the sign-in service hands out its public keys."""
    try:
        response = await client.get(settings.supabase_jwks_url, timeout=10)
        return response.status_code == 200 and bool(response.json()["keys"])
    except (httpx.HTTPError, ValueError, LookupError, TypeError):
        return False


async def standings(
    session: AsyncSession, settings: Settings, now: datetime | None = None
) -> list[Standing]:
    """Every part as it is now, with its last thirty days."""
    now = now or datetime.now(UTC)
    rows = await session.scalars(
        select(ServiceDay)
        .where(ServiceDay.day > now.date() - timedelta(days=SHOWN))
        .order_by(ServiceDay.day)
    )
    known: dict[str, dict[date, ServiceDay]] = {key: {} for key in NAMES}
    for row in rows:
        known.setdefault(row.part, {})[row.day] = row
    parts = {part.key: part for part in await look(session, settings, now)}
    if known["sign_in"]:
        parts["sign_in"] = _sign_in(max(known["sign_in"].values(), key=lambda row: row.day))
    return [
        Standing(part, _days(key, known[key], now), _out_since(part, known[key]))
        for key in NAMES
        if (part := parts.get(key))
    ]


def _sign_in(last: ServiceDay) -> Part:
    if last.worked_at == last.looked_at:
        says = "Supabase answers. It sends the links and checks who you are."
        return Part("sign_in", "fine", says, last.worked_at)
    says = "Supabase doesn't answer. Whoever is signed in already can go on."
    return Part("sign_in", "out", says, last.worked_at)


def _out_since(part: Part, days: dict[date, ServiceDay]) -> datetime | None:
    if part.state != "out":
        return None
    return part.worked_at or max(
        (row.worked_at for row in days.values() if row.worked_at), default=None
    )


def _days(key: Key, rows: dict[date, ServiceDay], now: datetime) -> list[Day]:
    shown = [now.date() - timedelta(days=back) for back in reversed(range(SHOWN))]
    first = min(rows, default=None)
    return [Day(day, _share(key, day, rows.get(day), first, now)) for day in shown]


def _share(
    key: Key, day: date, row: ServiceDay | None, first: date | None, now: datetime
) -> float | None:
    if key != "scheduler" or first is None or day < first:
        return row.worked / row.looked if row else None
    begins = datetime.combine(day, time(), UTC)
    # On its first day it only started when we began to look.
    began = row.first_at if row and day == first else begins
    should = (min(now, begins + DAY) - began) // EVERY
    looked = row.looked if row else 0
    # It can be a little late without having missed anything.
    return 1.0 if looked >= should - 1 else looked / should
