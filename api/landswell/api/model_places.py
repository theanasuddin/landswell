"""Connecting an account for models at any company, or a server of one's own, and finding out what
it has. Every key and address is tried before it's kept."""

import re
import uuid

from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.api.schemas import ModelConnectionIn, ModelPickIn
from landswell.core.config import Settings
from landswell.core.errors import ApiError
from landswell.core.limits import Limiter, too_much
from landswell.core.outside import CannotOpen
from landswell.db.models import ModelConnection
from landswell.llm import connections, elsewhere
from landswell.llm.catalog import Catalog, Kind, short_name
from landswell.llm.elsewhere import CannotDo, Found
from landswell.llm.errands import Errands
from landswell.llm.formats import Speaks
from landswell.llm.own import Chosen, NoSuchModel, NotConnected, read_chosen
from landswell.llm.places import (
    BY_ID,
    CUSTOM,
    NotAnAddress,
    Place,
    Provider,
    address_at,
    is_here,
    read_address,
    read_address_here,
)
from landswell.llm.providers import ModelError
from landswell.llm.trouble import in_words, trouble_with

# Each of these sends something to an address that somebody typed.
_tries = Limiter(40, 3600)
_KEY = re.compile(r"[\x21-\x7e]+")
_HEADER = re.compile(r"[A-Za-z][A-Za-z0-9-]*")
_OURS = {"host", "connection", "content-length", "content-type", "transfer-encoding", "user-agent"}


def count_one(user_id: uuid.UUID) -> None:
    if wait := _tries.wait_for(str(user_id)):
        raise too_much(wait)


def read_key(said: SecretStr | None) -> SecretStr | None:
    key = said.get_secret_value().strip() if said else ""
    if key and not _KEY.fullmatch(key):
        raise ApiError(422, "not_a_key", "That doesn't look like a key.", field="key")
    return SecretStr(key) if key else None


async def reach(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID, body: ModelConnectionIn
) -> tuple[Place, ModelConnection]:
    """Where their models are, once we've been there. Raises ApiError."""
    key, new_id = read_key(body.key), uuid.uuid4()
    if body.provider == CUSTOM:
        places = _own_server(body, key, new_id)
    elif (provider := BY_ID.get(body.provider)) and provider.here:
        errands = Errands.by(session, settings, user_id)
        places = _on_their_computer(body, provider, key, new_id, errands)
    elif provider:
        if key is None:
            raise ApiError(422, "no_key", "Paste a key.", field="key")
        try:
            address = address_at(provider, body.place)
        except NotAnAddress as exc:
            raise ApiError(422, "not_an_address", str(exc), field="place") from exc
        places = [Place(new_id, provider.name, address, provider.speaks, key)]
    else:
        raise ApiError(422, "no_such_provider", "We don't know this one.", field="provider")
    place = await _first_there(places)
    row = ModelConnection(
        id=new_id, user_id=user_id, provider=body.provider, name=place.name, speaks=place.speaks,
        address=place.address, header=place.header,
    )  # fmt: skip
    return place, row


def _own_server(body: ModelConnectionIn, key: SecretStr | None, new_id: uuid.UUID) -> list[Place]:
    header = (body.header or "").strip() or None
    if header and (not _HEADER.fullmatch(header) or header.lower() in _OURS):
        raise ApiError(422, "not_a_header", "A header looks like X-Api-Key.", field="header")
    try:
        address = read_address(body.place or "")
    except NotAnAddress as exc:
        raise ApiError(422, "not_an_address", str(exc), field="place") from exc
    speaks = address.speaks or body.speaks or "chat"
    host = address.at[0].split("/")[2]
    name = " ".join((body.name or "").split()) or host
    return [Place(new_id, name, at, speaks, key, header) for at in address.at]


def _on_their_computer(
    body: ModelConnectionIn,
    provider: Provider,
    key: SecretStr | None,
    new_id: uuid.UUID,
    errands: Errands,
) -> list[Place]:
    try:
        address = read_address_here(body.place or provider.address)
    except NotAnAddress as exc:
        raise ApiError(422, "not_an_address", str(exc), field="place") from exc
    name = " ".join((body.name or "").split())
    name = name or (provider.name if provider.keys_at else "Your computer")
    return [Place(new_id, name, at, "chat", key, errands=errands) for at in address.at]


async def _first_there(places: list[Place]) -> Place:
    """The first of a few addresses that has something to say about models."""
    for place in places:
        try:
            await elsewhere.list_models(place)
        except CannotOpen as exc:
            raise ApiError(422, "cannot_reach", str(exc), field="place") from exc
        except ModelError as exc:
            why = trouble_with(exc.status, str(exc), elsewhere=True)
            if why == "disconnected":
                said = f"{place.name} doesn't accept this key."
                raise ApiError(422, "key_refused", said, field="key") from exc
            if why in ("away", "not_running", "shut"):
                said = in_words(place.name, why, place)
                raise ApiError(422, "cannot_reach", said, field="place") from exc
            if exc.status in ("timeout", "unavailable"):
                said = f"{place.name} didn't answer. Check the address, or try again later."
                raise ApiError(422, "cannot_reach", said, field="place") from exc
            if why in ("nobody", "failed"):
                # Many don't have such a list, and this may be the wrong folder as well.
                continue
        return place
    return places[0]


async def try_key(
    session: AsyncSession, settings: Settings, row: ModelConnection, key: SecretStr
) -> None:
    """Raises ApiError when the place doesn't accept it."""
    speaks: Speaks = row.speaks  # type: ignore[assignment]
    errands = Errands.by(session, settings, row.user_id) if is_here(row.address) else None
    place = Place(row.id, row.name, row.address, speaks, read_key(key), row.header, errands)
    await _first_there([place])


async def models_there(
    session: AsyncSession, settings: Settings, row: ModelConnection | None, catalog: Catalog
) -> tuple[list[tuple[Found, int | None]], str | None]:
    """What a connection has, each with its strength if anyone has measured it, and the name of
    the strongest."""
    place = _open(session, settings, row)
    provider = BY_ID.get(row.provider) if row else None
    if provider and not provider.lists:
        return [], None
    try:
        found = await elsewhere.list_models(place)
    except CannotOpen as exc:
        raise ApiError(422, "cannot_reach", str(exc)) from exc
    except ModelError as exc:
        why = trouble_with(exc.status, str(exc), elsewhere=True)
        if why in ("nobody", "failed") and exc.status not in ("timeout", "unavailable"):
            return [], None
        raise ApiError(409, "model_silent", in_words(place.name, why, place)) from exc
    known = await catalog.by_short_name()
    there: list[tuple[Found, int | None]] = []
    for each in found:
        listed = known.get(short_name(each.name))
        title = listed.title if listed and each.title == each.name else each.title
        there.append((Found(each.name, title), listed.strength if listed else None))
    best = max(there, key=lambda each: each[1] or 0, default=None)
    return there, best[0].name if best and best[1] else None


async def found_there(
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    kind: Kind,
    wanted: ModelPickIn,
    catalog: Catalog,
) -> Chosen:
    """A model in one of their connections, once it has answered. Commits the session, because
    that takes a while. Raises NotConnected, NoSuchModel and ApiError."""
    assert wanted.at is not None
    name = (wanted.name or "").strip()
    if not name:
        raise NoSuchModel
    row = await connections.find(session, user_id, wanted.at)
    place = _open(session, settings, row)
    chosen = await read_chosen(session, user_id)
    await session.commit()
    for work, each in chosen.items():
        # Whoever can work for the agent can do everything else too.
        if (each.at, each.name) == (wanted.at, name) and (work == "agent" or kind != "agent"):
            return each
    count_one(user_id)
    listed = (await catalog.by_short_name()).get(short_name(name))
    title = listed.title if listed else name.rsplit("/", 1)[-1]
    try:
        manners = await elsewhere.learn(place, name, title, tools=kind == "agent")
    except CannotDo as exc:
        raise ApiError(422, "no_use", str(exc), field="name") from exc
    except ModelError as exc:
        why = trouble_with(exc.status, str(exc), elsewhere=True)
        said = in_words(title, why, place)
        raise ApiError(409, "model_silent", said, field="name") from exc
    return Chosen(name=name, title=title, own=True, at=place.id, manners=manners)


def _open(session: AsyncSession, settings: Settings, row: ModelConnection | None) -> Place:
    place = connections.place_of(session, settings, row) if row else None
    if place is None:
        raise NotConnected
    return place
