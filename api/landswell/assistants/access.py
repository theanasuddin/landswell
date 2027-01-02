"""Letting an app in, the way OAuth 2.1 has it: the person says yes on our page, the app gets a
code that's good for two minutes, and swaps it for a key. The key ends after an hour, and a second
one gets it the next.

We keep hashes only. A key opens what `landswell.assistants.tools` can do and nothing else.
"""

import base64
import hashlib
import hmac
import secrets
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.assistants import apps
from landswell.assistants.apps import App, WrongApp, place_of
from landswell.db.models import Assistant, AssistantKey

type Kind = Literal["code", "access", "refresh"]

CODE_LASTS = timedelta(minutes=2)
ACCESS_LASTS = timedelta(hours=1)
# An app that hasn't come by for this long has to be let in again.
REFRESH_LASTS = timedelta(days=60)
# An app whose answer got lost asks once more with the key it has. Later than this, someone else
# has the key.
ASKED_TWICE = timedelta(minutes=1)
# How exactly we know when an app was here last.
SEEN = timedelta(minutes=1)
PREFIX = "lw_"
LOOK, CHANGE = "read", "write"
SCOPES = (LOOK, CHANGE)


class NotAllowed(Exception):
    """What an app hears when its code or key is no good. `error` is a word from OAuth."""

    def __init__(self, error: str, message: str) -> None:
        super().__init__(message)
        self.error = error


@dataclass(frozen=True)
class Wish:
    """An app that wants in, as it says so in the address of our page."""

    app_id: str
    return_to: str
    challenge: str
    method: str = "S256"
    wants: str = "code"
    scope: str | None = None
    state: str | None = None
    resource: str | None = None

    @property
    def to_change(self) -> bool:
        """Whether it asks to change things too. One that names nothing wants all there is."""
        named = set((self.scope or "").split()) & {*SCOPES}
        return not named or CHANGE in named


@dataclass(frozen=True)
class Keys:
    access: str
    refresh: str
    may_change: bool

    @property
    def scope(self) -> str:
        return " ".join(SCOPES if self.may_change else (LOOK,))


@dataclass(frozen=True)
class Visitor:
    """Whoever shows a good key: an app, and the person who let it in."""

    user_id: uuid.UUID
    assistant_id: uuid.UUID
    name: str
    may_change: bool


def address_of(site: str) -> str:
    """Where an app finds us."""
    return f"{site}/mcp"


# On our page


async def look(session: AsyncSession, site: str, wish: Wish) -> App:
    """Who it is. Raises WrongApp when nobody should be sent back there."""
    app = await apps.find(session, wish.app_id)
    if not app.may_return_to(wish.return_to):
        raise WrongApp(f"{app.name} wants you sent to an address that it hasn't told us about.")
    if wish.wants != "code" or wish.method != "S256" or not 43 <= len(wish.challenge) <= 128:
        raise WrongApp(f"{app.name} asked in a way that isn't safe, so we can't let it in.")
    if not _is_ours(wish.resource, site):
        raise WrongApp(f"{app.name} asked for another place. Check the address you gave it.")
    return app


async def let_in(
    session: AsyncSession, site: str, user_id: uuid.UUID, wish: Wish, *, may_change: bool
) -> str:
    """Where the person goes back to, with a code for the app. The caller commits."""
    app = await look(session, site, wish)
    now = datetime.now(UTC)
    await session.execute(
        delete(Assistant).where(
            Assistant.user_id == user_id,
            or_(
                # It never came with its code.
                Assistant.connected_at.is_(None) & (Assistant.allowed_at < now - ACCESS_LASTS),
                Assistant.used_at < now - REFRESH_LASTS,
            ),
        )
    )
    assistant = Assistant(
        id=uuid.uuid4(), user_id=user_id, app_id=app.id, name=app.name,
        place=place_of(wish.return_to), may_change=may_change and wish.to_change,
    )  # fmt: skip
    session.add(assistant)
    await session.flush()
    about = {"return_to": wish.return_to, "challenge": wish.challenge, "app": app.id}
    code = _new_key(session, assistant.id, "code", now + CODE_LASTS, about)
    return _back_with(wish, site, code=code)


async def turn_away(session: AsyncSession, site: str, wish: Wish) -> str:
    """Where the person goes back to after a no."""
    await look(session, site, wish)
    return _back_with(wish, site, error="access_denied")


def _back_with(wish: Wish, site: str, **said: str) -> str:
    parts = urlsplit(wish.return_to)
    query = [*parse_qsl(parts.query, keep_blank_values=True), *said.items()]
    if wish.state is not None:
        query.append(("state", wish.state))
    # So that the app can tell our answer from another site's.
    query.append(("iss", site))
    return urlunsplit(parts._replace(query=urlencode(query)))


def _is_ours(resource: str | None, site: str) -> bool:
    """Apps name the address that the person gave them. Older ones don't."""
    return resource is None or resource.rstrip("/").lower() in (address_of(site), site)


# Keys


async def swap_code(
    session: AsyncSession, site: str, *, code: str, app_id: str, return_to: str, verifier: str,
    resource: str | None,
) -> Keys:  # fmt: skip
    """The first keys of an app. Commits. Raises NotAllowed."""
    key, assistant = await _find(session, code, "code")
    if key.used_at:
        # Two have the same code, so one of them has stolen it.
        await _end(session, assistant.id)
        raise NotAllowed("invalid_grant", "This code was used before.")
    about = key.details or {}
    proof = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    fits = (about["app"], about["return_to"]) == (app_id, return_to)
    if not fits or not hmac.compare_digest(proof, str(about["challenge"]).encode()):
        raise NotAllowed("invalid_grant", "This code is for another app.")
    if not _is_ours(resource, site):
        raise NotAllowed("invalid_target", "That isn't an address of ours.")
    now = datetime.now(UTC)
    key.used_at = assistant.connected_at = assistant.used_at = now
    keys = _new_keys(session, assistant, now)
    await session.commit()
    return keys


async def swap_refresh(session: AsyncSession, *, refresh: str, app_id: str | None) -> Keys:
    """The next keys of an app. Commits. Raises NotAllowed."""
    key, assistant = await _find(session, refresh, "refresh")
    now = datetime.now(UTC)
    if app_id not in (None, assistant.app_id):
        raise NotAllowed("invalid_grant", "This key is for another app.")
    if key.used_at and key.used_at < now - ASKED_TWICE:
        await _end(session, assistant.id)
        raise NotAllowed("invalid_grant", "This key was used before. Connect again.")
    key.used_at = key.used_at or now
    assistant.used_at = now
    await session.execute(
        delete(AssistantKey).where(
            AssistantKey.assistant_id == assistant.id,
            or_(
                AssistantKey.ends_at < now,
                (AssistantKey.kind == "refresh") & (AssistantKey.used_at < now - REFRESH_LASTS / 2),
            ),
        )
    )
    keys = _new_keys(session, assistant, now)
    await session.commit()
    return keys


async def who_has(session: AsyncSession, access: str) -> Visitor | None:
    """Whose key it is, if it's good. Commits when that says when the app was last here."""
    if not access.startswith(PREFIX):
        return None
    now = datetime.now(UTC)
    found = (
        await session.execute(
            select(Assistant)
            .join(AssistantKey, AssistantKey.assistant_id == Assistant.id)
            .where(
                AssistantKey.digest == _digest(access),
                AssistantKey.kind == "access",
                AssistantKey.ends_at > now,
            )
        )
    ).scalar_one_or_none()
    if found is None:
        return None
    visitor = Visitor(found.user_id, found.id, found.name, found.may_change)
    if found.used_at is None or found.used_at < now - SEEN:
        await session.execute(update(Assistant).where(Assistant.id == found.id).values(used_at=now))
        await session.commit()
    return visitor


async def give_up(session: AsyncSession, key: str) -> None:
    """An app says that it's done. Commits."""
    found = await session.scalar(
        select(AssistantKey.assistant_id).where(AssistantKey.digest == _digest(key))
    )
    if found:
        await _end(session, found)


async def connected(session: AsyncSession, user_id: uuid.UUID) -> Sequence[Assistant]:
    """The apps that someone has let in, the latest first."""
    found = await session.scalars(
        select(Assistant)
        .where(
            Assistant.user_id == user_id,
            Assistant.connected_at.is_not(None),
            Assistant.used_at > datetime.now(UTC) - REFRESH_LASTS,
        )
        .order_by(Assistant.connected_at.desc())
    )
    return found.all()


async def send_away(session: AsyncSession, user_id: uuid.UUID, assistant_id: uuid.UUID) -> bool:
    """Returns whether there was one. Its keys stop working at once. The caller commits."""
    gone = await session.scalar(
        delete(Assistant)
        .where(Assistant.id == assistant_id, Assistant.user_id == user_id)
        .returning(Assistant.id)
    )
    return gone is not None


async def _find(session: AsyncSession, key: str, kind: Kind) -> tuple[AssistantKey, Assistant]:
    """Two requests with the same key wait for each other."""
    row = (
        await session.execute(
            select(AssistantKey, Assistant)
            .join(Assistant, Assistant.id == AssistantKey.assistant_id)
            .where(
                AssistantKey.digest == _digest(key),
                AssistantKey.kind == kind,
                AssistantKey.ends_at > datetime.now(UTC),
            )
            .with_for_update()
        )
    ).one_or_none()
    if row is None:
        raise NotAllowed("invalid_grant", "This has ended. Connect again.")
    return row[0], row[1]


async def _end(session: AsyncSession, assistant_id: uuid.UUID) -> None:
    await session.execute(delete(Assistant).where(Assistant.id == assistant_id))
    await session.commit()


def _new_keys(session: AsyncSession, assistant: Assistant, now: datetime) -> Keys:
    return Keys(
        access=_new_key(session, assistant.id, "access", now + ACCESS_LASTS),
        refresh=_new_key(session, assistant.id, "refresh", now + REFRESH_LASTS),
        may_change=assistant.may_change,
    )


def _new_key(
    session: AsyncSession, assistant_id: uuid.UUID, kind: Kind, ends_at: datetime,
    details: dict[str, Any] | None = None,
) -> str:  # fmt: skip
    key = PREFIX + secrets.token_urlsafe(32)
    session.add(
        AssistantKey(
            digest=_digest(key), assistant_id=assistant_id, kind=kind, ends_at=ends_at,
            details=details,
        )
    )  # fmt: skip
    return key


def _digest(key: str) -> bytes:
    """A key is as long as a hash and nobody can guess it, so a fast one will do."""
    return hashlib.sha256(key.encode()).digest()
