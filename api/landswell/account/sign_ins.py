"""Supabase Auth's own table of people who can sign in, in the `auth` schema.

There's no such table without Supabase, on a laptop or in the tests. Everyone who shows a
valid token has an account there.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.errors import ApiError

_THERE = text("select to_regclass('auth.users') is not null")


async def is_known(session: AsyncSession, user_id: uuid.UUID) -> bool:
    """A token stays valid for up to an hour, also when the account it's for has been deleted."""
    if not await session.scalar(_THERE):
        return True
    known = text("select exists (select 1 from auth.users where id = :user_id)")
    return bool(await session.scalar(known, {"user_id": user_id}))


async def has_address(session: AsyncSession, user_id: uuid.UUID, email: str | None) -> bool:
    """Whether this is the account with that email address."""
    if not email or not await session.scalar(_THERE):
        return False
    theirs = text("select email = lower(:email) from auth.users where id = :user_id")
    return bool(await session.scalar(theirs, {"user_id": user_id, "email": email}))


@dataclass(frozen=True)
class Standing:
    # Whether they haven't signed out of it, here or from another device.
    is_open: bool
    # Whether they want a code from their phone as well: see `landswell.account.second_step`.
    two_steps: bool


async def standing(
    session: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID | None
) -> Standing:
    """What Supabase knows about a session by now. Its token says how things were up to an hour
    ago."""
    if not await session.scalar(text("select to_regclass('auth.sessions') is not null")):
        return Standing(is_open=True, two_steps=False)
    asked = text(
        "select exists (select 1 from auth.sessions where id = cast(:session_id as uuid)), "
        "exists (select 1 from auth.mfa_factors where user_id = :user_id and status = 'verified')"
    )
    who = {"user_id": user_id, "session_id": session_id}
    is_open, two_steps = (await session.execute(asked, who)).one()
    return Standing(is_open=is_open or session_id is None, two_steps=two_steps)


def signed_out() -> ApiError:
    return ApiError(401, "signed_out", "You've signed out here. Sign in again.")


def deleted() -> ApiError:
    return ApiError(401, "account_deleted", "This account has been deleted.")


async def renew_invitation(session: AsyncSession, email: str) -> None:
    """Supabase only sends sign-in links to a confirmed address. The link in an invitation confirms
    it, but only for an hour, and whoever comes later could ask for a new link and never get one.

    So asking for one confirms the address of someone who was invited. That lets nobody else in,
    because the new link goes to the same inbox as the invitation. The caller commits."""
    if await session.scalar(_THERE):
        confirmed = text(
            "update auth.users set email_confirmed_at = now(), updated_at = now() "
            "where email = lower(:email) and invited_at is not null "
            "and email_confirmed_at is null and deleted_at is null"
        )
        await session.execute(confirmed, {"email": email})


async def delete(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Their sessions and linked GitHub accounts go with it. The caller commits."""
    if await session.scalar(_THERE):
        gone = text("delete from auth.users where id = :user_id")
        await session.execute(gone, {"user_id": user_id})
