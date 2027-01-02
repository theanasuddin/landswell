"""How each part of Landswell is doing right now, by what the database remembers about it.

Nothing is asked for this, except for the sign-in service: see landswell.status.days. So the page
can't wear anyone out, however often it's opened. It never says who uses what, and never shows an
error as it came, because those can name addresses and accounts.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.backup.weekly import LATE, last_copy
from landswell.core.config import Settings
from landswell.db.models import IS_SITE, Company, Email, ModelCall
from landswell.emails.outbox import why_stuck
from landswell.llm.providers import SHARED
from landswell.llm.router import models_at_rest
from landswell.llm.use import there
from landswell.tasks.trouble import UNREAD, last_tick

type State = Literal["fine", "partly", "out"]
Key = Literal["scheduler", "sign_in", "boards", "sites", "models", "emails", "copies"]
# In the order that the page shows them.
NAMES: dict[Key, str] = {
    "scheduler": "The scheduler",
    "sign_in": "Signing in",
    "boards": "Employers' job boards",
    "sites": "Job sites",
    "models": "The free language models",
    "emails": "Emails",
    "copies": "The weekly copy",
}
# It runs every minute. One that's late is no news.
SLOW, GONE = timedelta(minutes=5), timedelta(minutes=30)
# So many boards can have moved or be out for a day, and it says nothing about us.
A_FEW = 0.1


@dataclass(frozen=True)
class Part:
    key: Key
    state: State
    # "31 of 32 were read within a day."
    says: str
    # When it last did what it's there for.
    worked_at: datetime | None = None
    # When it's likely to be back.
    back_at: datetime | None = None


async def look(session: AsyncSession, settings: Settings, now: datetime) -> list[Part]:
    """All but the sign-in service."""
    found = [
        await _scheduler(session, now),
        await _boards(session, now),
        await _sites(session, now),
        await _models(session, settings),
        await _emails(session, now) if settings.can_email else None,
        await _copies(session, now),
    ]
    return [part for part in found if part]


async def _scheduler(session: AsyncSession, now: datetime) -> Part:
    last = await last_tick(session)
    late = now - last if last else None
    state: State = "fine"
    if late is None or late > GONE:
        state = "out"
    elif late > SLOW:
        state = "partly"
    return Part("scheduler", state, "It reads job boards and sends emails, every minute.", last)


async def _boards(session: AsyncSession, now: datetime) -> Part | None:
    watched = await _watched(session, sites=False)
    if not watched:
        return None
    unread = _unread(watched, now)
    state: State = "fine"
    if len(unread) == len(watched):
        state = "out"
    elif len(unread) > max(1, A_FEW * len(watched)):
        state = "partly"
    says = f"{len(watched) - len(unread)} of {len(watched)} were read within a day."
    return Part("boards", state, says, _latest(watched))


async def _sites(session: AsyncSession, now: datetime) -> Part | None:
    watched = await _watched(session, sites=True)
    if not watched:
        return None
    unread = {site.name for site in _unread(watched, now)}
    if not unread:
        says = f"{_joined([site.name for site in watched])} were read within a day."
        return Part("sites", "fine", says, _latest(watched))
    missing = _joined([site.name for site in watched if site.name in unread])
    says = f"Nothing new from {missing} for more than a day."
    state: State = "out" if len(unread) == len(watched) else "partly"
    return Part("sites", state, says, _latest(watched))


async def _watched(session: AsyncSession, *, sites: bool) -> Sequence[Company]:
    which = IS_SITE if sites else ~IS_SITE
    rows = await session.scalars(
        select(Company).where(Company.on_watchlist, which).order_by(Company.id)
    )
    return rows.all()


def _unread(watched: Sequence[Company], now: datetime) -> list[Company]:
    return [each for each in watched if (each.last_success_at or each.created_at) < now - UNREAD]


def _latest(watched: Sequence[Company]) -> datetime | None:
    return max((each.last_success_at for each in watched if each.last_success_at), default=None)


async def _models(session: AsyncSession, settings: Settings) -> Part:
    models = there(settings)
    resting = await models_at_rest(session)
    back = [resting[key] for model in models if (key := (model.provider, model.name)) in resting]
    awake = len(models) - len(back)
    worked_at = await session.scalar(
        select(func.max(ModelCall.created_at)).where(
            ModelCall.status == "ok", ModelCall.provider.in_(SHARED)
        )
    )
    if back and not awake:
        says = "All of them are busy. Letters and answers wait until one is back."
        return Part("models", "out", says, worked_at, min(back))
    says = f"{awake} of {len(models)} take questions right now."
    # One is enough for a letter, and with few left it takes longer.
    return Part("models", "fine" if awake > 1 else "partly", says, worked_at)


async def _emails(session: AsyncSession, now: datetime) -> Part:
    sent_at = await session.scalar(select(func.max(Email.sent_at)))
    if await why_stuck(session, now):
        return Part("emails", "out", "The last one didn't go out. We'll try again.", sent_at)
    return Part("emails", "fine", "The last one went out.", sent_at)


async def _copies(session: AsyncSession, now: datetime) -> Part | None:
    last = await last_copy(session)
    if last is None:
        return None
    fine = last.made_at > now - LATE
    says = (
        "It's encrypted, kept apart from the database, and was put back once as a test."
        if fine
        else "There should be one every week, and the last one is older."
    )
    return Part("copies", "fine" if fine else "out", says, last.made_at)


def _joined(names: Sequence[str]) -> str:
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))
