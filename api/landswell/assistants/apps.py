"""Which app wants to get in: what it's called, and where people go back to from our page.

Claude and ChatGPT describe themselves in a small file on their own site, and its address is their
ID. Other programs tell us the same when they first come, and we give them an ID.
"""

import ipaddress
import json
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import SplitResult, urlsplit

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.outside import CannotOpen, read_small_file
from landswell.db.models import Assistant, AssistantApp

# How long we trust what an app said about itself before we read it again.
FRESH = timedelta(days=1)
# An app that nobody let in by then isn't coming back.
UNUSED = timedelta(days=2)
MOST_BYTES = 20_000
MOST_ADDRESSES = 20
MOST_LETTERS = 2_000
# Programs on someone's computer open themselves with an address like cursor://. The rules for
# them ask for a name with a dot in it, which these don't have.
OWN_SCHEMES = {"cursor", "vscode", "vscode-insiders", "windsurf", "zed", "claude", "jan", "raycast"}
_SCHEME = re.compile(r"[a-z][a-z0-9+\-]*(\.[a-z0-9+\-]+)+\Z")


class WrongApp(Exception):
    """Nobody can be sent back to this app. It has words for the person."""


@dataclass(frozen=True)
class App:
    id: str
    name: str
    returns_to: tuple[str, ...]

    def may_return_to(self, address: str) -> bool:
        """It has to be one of those it named. A program on the person's own computer takes
        whatever port is free, so that may differ."""
        return any(address == each or _only_port_differs(address, each) for each in self.returns_to)


def place_of(address: str) -> str | None:
    """The site that an address leads to. None for a program on the person's own computer."""
    parts = urlsplit(address)
    return None if parts.scheme != "https" or _is_loopback(parts) else parts.hostname


def is_fine(address: str) -> bool:
    """Whether we'd send anyone there: a site with https, or a program on their own computer."""
    if len(address) > MOST_LETTERS or re.search(r"[\s\\<>\"]", address):
        return False
    try:
        parts = urlsplit(address)
        _ = parts.port
    except ValueError:
        return False
    if parts.fragment or parts.username or parts.password:
        return False
    match parts.scheme:
        case "https":
            return bool(parts.hostname)
        case "http":
            return _is_loopback(parts)
        case scheme:
            return scheme in OWN_SCHEMES or bool(_SCHEME.match(scheme))


def _is_loopback(parts: SplitResult) -> bool:
    host = parts.hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _only_port_differs(one: str, other: str) -> bool:
    first, second = urlsplit(one), urlsplit(other)
    return (
        first.scheme == second.scheme == "http"
        and _is_loopback(first)
        and (first.hostname, first.path, first.query)
        == (second.hostname, second.path, second.query)
    )


# Finding one


async def find(session: AsyncSession, app_id: str) -> App:
    """Commits when it had to read about it. Raises WrongApp."""
    known = await session.get(AssistantApp, app_id)
    describes_itself = app_id.startswith("https://")
    if known and (not describes_itself or known.read_at > datetime.now(UTC) - FRESH):
        return App(known.id, known.name, tuple(known.returns_to))
    if not describes_itself:
        raise WrongApp("We don't know this app any more. Remove Landswell there and add it again.")
    app = await _read(app_id)
    await _keep(session, app)
    await session.commit()
    return app


async def _read(app_id: str) -> App:
    """What an app says about itself on its own site."""
    parts = urlsplit(app_id)
    if not is_fine(app_id) or parts.path in ("", "/") or "/." in parts.path:
        raise WrongApp("This app gave an address that says nothing about it.")
    try:
        said: Any = json.loads(await read_small_file(app_id, MOST_BYTES))
    except (CannotOpen, ValueError) as exc:
        raise WrongApp(
            f"We couldn't find out which app this is. {parts.hostname} didn't say."
        ) from exc
    if not isinstance(said, dict) or said.get("client_id") != app_id:
        raise WrongApp(f"What {parts.hostname} says about this app is about another one.")
    name, returns_to = described(said)
    return App(app_id, name or parts.hostname or "", returns_to)


def described(said: dict[str, Any]) -> tuple[str | None, tuple[str, ...]]:
    """The name of an app and where it may have people sent back to. Raises WrongApp."""
    there: Any = said.get("redirect_uris")
    if not isinstance(there, list) or not 1 <= len(there) <= MOST_ADDRESSES:
        raise WrongApp("This app doesn't say where to go back to.")
    addresses = [each for each in there if isinstance(each, str) and is_fine(each)]
    if len(addresses) < len(there):
        raise WrongApp("This app wants people sent to an address that isn't safe.")
    return _name_in(said.get("client_name")), tuple(addresses)


def _name_in(said: object) -> str | None:
    """As much of a name as fits into a sentence."""
    if not isinstance(said, str):
        return None
    words = " ".join("".join(each for each in said if each.isprintable()).split())
    return words[:60].strip() or None


async def register(session: AsyncSession, said: dict[str, Any]) -> App:
    """An app that tells us about itself. The caller commits. Raises WrongApp."""
    name, returns_to = described(said)
    app = App(secrets.token_urlsafe(18), name or "An app without a name", returns_to)
    await _forget_unused(session)
    await _keep(session, app)
    return app


async def _keep(session: AsyncSession, app: App) -> None:
    values = {"name": app.name, "returns_to": list(app.returns_to), "read_at": datetime.now(UTC)}
    await session.execute(
        insert(AssistantApp)
        .values(id=app.id, **values)
        .on_conflict_do_update(index_elements=["id"], set_=values)
    )


async def _forget_unused(session: AsyncSession) -> None:
    await session.execute(
        delete(AssistantApp).where(
            AssistantApp.read_at < datetime.now(UTC) - UNUSED,
            AssistantApp.id.not_in(select(Assistant.app_id)),
        )
    )
