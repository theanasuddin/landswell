"""The second step at sign-in, for whoever wants it: a code from an app on their phone.

Supabase keeps the phones and checks the codes. Once someone has one, a token that only took the
link from the email opens nothing here (`landswell.core.auth`).

What Supabase doesn't have is a way back in without the phone. So everyone gets a spare code to keep
on paper. It works once and turns the second step off, and it takes the email as well. The scheduler
writes to people whenever their second step goes on or off, in case it wasn't them.
"""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import Profile, SecondStep
from landswell.emails.outbox import put
from landswell.emails.page import Buttons, Item, Link, Listing, Page

# Without letters and digits that look alike. Sixteen of them can't be guessed.
_LETTERS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
_GROUPS, _LONG = 4, 4
_THERE = text("select to_regclass('auth.mfa_factors') is not null")


class WrongCode(Exception):
    """It isn't their spare code, or it's been used."""


async def new_spare_code(session: AsyncSession, user_id: uuid.UUID) -> str:
    """Shown once. The one before it stops working. The caller commits."""
    groups = ("".join(secrets.choice(_LETTERS) for _ in range(_LONG)) for _ in range(_GROUPS))
    code = "-".join(groups)
    values = {"spare_hash": _hash(code), "spare_made_at": datetime.now(UTC)}
    await session.execute(
        insert(SecondStep)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    return code


async def turn_off_with_spare_code(
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    code: str,
    session_id: uuid.UUID | None,
) -> None:
    """For someone whose phone is gone. Signs them out everywhere else, because the phone may be
    in somebody's hands. The caller commits. Raises WrongCode."""
    row = await session.get(SecondStep, user_id, with_for_update=True)
    if row is None or not row.spare_hash or not hmac.compare_digest(row.spare_hash, _hash(code)):
        raise WrongCode
    if await session.scalar(_THERE):
        who = {"user_id": user_id, "session_id": session_id}
        await session.execute(text("delete from auth.mfa_factors where user_id = :user_id"), who)
        others = "delete from auth.sessions where user_id = :user_id and id is distinct from "
        await session.execute(text(others + "cast(:session_id as uuid)"), who)
    await session.delete(row)
    await _tell(session, _off(settings, with_spare_code=True), user_id)


def _hash(code: str) -> bytes:
    """However they typed it: in small letters, with spaces, without the dashes."""
    return hashlib.sha256("".join(filter(str.isalnum, code.upper())).encode()).digest()


async def tell_of_changes(session: AsyncSession, settings: Settings) -> int:
    """Write to everyone whose second step went on or off. The caller commits."""
    if not await session.scalar(_THERE):
        return 0
    found = await session.execute(
        text("select distinct user_id from auth.mfa_factors where status = 'verified'")
    )
    have_one = {user_id for (user_id,) in found}
    known = {row.user_id: row for row in await session.scalars(select(SecondStep))}
    new = [who for who in have_one if who not in known or known[who].told_at is None]
    told = 0
    # An account has no profile here before its first visit.
    for who in await session.scalars(select(Profile.user_id).where(Profile.user_id.in_(new))):
        now = datetime.now(UTC)
        await session.execute(
            insert(SecondStep)
            .values(user_id=who, told_at=now)
            .on_conflict_do_update(index_elements=["user_id"], set_={"told_at": now})
        )
        await _tell(session, _on(settings), who)
        told += 1
    for who, row in known.items():
        if who in have_one:
            continue
        await session.execute(delete(SecondStep).where(SecondStep.user_id == who))
        # Someone who never finished turning it on has nothing to hear.
        if row.told_at:
            await _tell(session, _off(settings), who)
            told += 1
    return told


async def _tell(session: AsyncSession, page: Page, user_id: uuid.UUID) -> None:
    await put(session, page, kind="account", key=f"account:{uuid.uuid4()}", user_id=user_id)


def _on(settings: Settings) -> Page:
    return Page(
        subject="Signing in to Landswell takes two steps now",
        preview="After the link from your email comes a code from your phone.",
        heading="Signing in takes two steps now",
        date="",
        summary="After the link from your email, Landswell asks for a code from the app on your "
        "phone. Someone who gets into your mail still can't get in here.",
        blocks=(
            Listing(
                "Good to know",
                (
                    Item(
                        "Keep your spare code away from your phone",
                        "It lets you in when the phone is gone. You can make a new one in "
                        "Settings.",
                        _place(settings),
                    ),
                    _if_it_wasnt_you(settings),
                ),
            ),
        ),
        small_print=_WHY,
    )


def _off(settings: Settings, *, with_spare_code: bool = False) -> Page:
    how = (
        "Someone signed in with the link from your email and used your spare code. That turned the "
        "second step off and signed you out on all other devices."
        if with_spare_code
        else "From now on the link from your email is enough to sign in."
    )
    again = "Set it up again with your new phone" if with_spare_code else "Turn it on again"
    return Page(
        subject="Signing in to Landswell takes one step again",
        preview=how,
        heading="Signing in takes one step again",
        date="",
        summary=how,
        blocks=(
            Buttons((Link(again, _place(settings)),)),
            Listing("", (_if_it_wasnt_you(settings),)),
        ),
        small_print=_WHY,
    )


_WHY = "You get this email whenever the way you sign in changes. It can't be switched off."


def _if_it_wasnt_you(settings: Settings) -> Item:
    return Item(
        "This wasn't you?",
        "Change the password of your email account first. Then sign in here, sign out everywhere "
        "else in Settings, and answer this email so that we can help.",
        _place(settings),
    )


def _place(settings: Settings) -> str:
    return f"{settings.web_url}/settings#sign-in"
