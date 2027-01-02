"""The language models: what the shared ones have done, which one someone wants for what, and an
account of their own to pay for a stronger one."""

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from landswell.api import model_places
from landswell.api.model_places import found_there
from landswell.api.problems import NONE, NOT_NOW, Responses, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    ConnectedModelOut,
    ConnectedModelsOut,
    ConnectIn,
    CreditOut,
    ErrorOut,
    ModelAccountOut,
    ModelChoicesOut,
    ModelCompanyIn,
    ModelCompanyOut,
    ModelConnectionIn,
    ModelConnectionOut,
    ModelKeyIn,
    ModelPickIn,
    ModelProviderOut,
    ModelProvidersOut,
    ModelsOut,
    ModelUseOut,
    OfferedModelOut,
    OfferOut,
    PickedModelOut,
    SharedModelOut,
    WorkOut,
)
from landswell.core.auth import CurrentUser, CurrentUserDep, not_in_the_demo
from landswell.core.config import Settings
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.core.sealing import can_seal
from landswell.db import repositories
from landswell.db.models import ModelAccount, ModelCall, ModelConnection
from landswell.llm import connections, openrouter, own
from landswell.llm.catalog import (
    KINDS,
    Catalog,
    Kind,
    best_for_its_price,
    best_free,
    strongest,
)
from landswell.llm.own import Chosen
from landswell.llm.places import PROVIDERS
from landswell.llm.providers import PROVIDER_NAMES, SHARED, Model, Shared, is_configured
from landswell.llm.router import refused_by
from landswell.llm.trouble import in_words, trouble_with
from landswell.llm.use import there, use_of_models

router = APIRouter(
    prefix="/models",
    tags=["models"],
    responses=ERROR_RESPONSES,
    dependencies=[not_in_the_demo("The demo doesn't ask any models.")],
)
_DOWN: Responses = {503: {"model": ErrorOut, "description": "OpenRouter doesn't answer"}}


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _catalog(request: Request) -> Catalog:
    return request.app.state.catalog


SettingsDep = Annotated[Settings, Depends(_settings)]
CatalogDep = Annotated[Catalog, Depends(_catalog)]


@router.get("")
async def list_models(
    user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> ModelsOut:
    """How much each shared model did in the last 24 hours, for everyone together."""
    return ModelsOut(
        models=[
            ModelUseOut(
                name=use.model.short_name,
                provider=PROVIDER_NAMES[use.model.provider],
                questions=use.questions,
                questions_a_day=use.model.questions_a_day,
                tokens=use.tokens,
                tokens_a_day=use.model.tokens_a_day,
                seconds=use.seconds,
                back_at=use.back_at,
            )
            for use in await use_of_models(session, settings)
        ]
    )


# Which one for what


async def now_for(session: SessionDep, settings: Settings, user: CurrentUser) -> ModelChoicesOut:
    chosen = await own.read_chosen(session, user.id)
    account = await own.account_of(session, user.id)
    refused = await refused_by(session, user.id)
    last = await own.last_calls(session, user.id)
    return ModelChoicesOut(
        work=[
            WorkOut(
                kind=kind,
                picked=_picked(chosen.get(kind)),
                usual=[
                    SharedModelOut(name=model.short_name, title=model.title)
                    for model in own.usual(settings, kind, refused)
                ],
            )
            for kind in KINDS
        ],
        companies=[
            ModelCompanyOut(
                company=each,
                models=[model.title for model in there(settings) if model.provider == each],
                allowed=each not in refused,
            )
            for each in SHARED
            if is_configured(settings, each)
        ],
        account=_account(settings, account, chosen, last.get("openrouter")) if account else None,
        connect_at=f"{settings.openrouter_site}/auth" if can_seal(settings) else None,
        connections=[
            _connection(session, settings, row, chosen, last)
            for row in await connections.connections_of(session, user.id)
        ],
    )


def _picked(chosen: Chosen | None) -> PickedModelOut | None:
    if chosen is None:
        return None
    return PickedModelOut(name=chosen.name, title=chosen.title, own=chosen.own, at=chosen.at)


def _connection(
    session: SessionDep,
    settings: Settings,
    row: ModelConnection,
    chosen: dict[Kind, Chosen],
    last: Mapping[str, ModelCall],
) -> ModelConnectionOut:
    out = ModelConnectionOut.model_validate(
        {
            **{name: getattr(row, name) for name in ("id", "provider", "name", "address")},
            "speaks": row.speaks,
            "connected_at": row.connected_at,
            "trouble": None,
            "said": None,
        }
    )
    place = connections.place_of(session, settings, row)
    if place is None:
        out.trouble = "disconnected"
        out.said = "We've lost the key to this account. Paste it again."
        return out
    call = last.get(place.in_log)
    if call and call.status != "ok" and call.created_at > row.connected_at:
        titles = {each.name: each.title for each in chosen.values() if each.at == row.id}
        out.trouble = trouble_with(call.status, call.error, elsewhere=True)
        out.said = in_words(titles.get(call.model, "Your model"), out.trouble, place)
    return out


def _account(
    settings: Settings,
    account: ModelAccount,
    chosen: dict[Kind, Chosen],
    last: ModelCall | None,
) -> ModelAccountOut:
    out = ModelAccountOut(
        connected_at=account.connected_at,
        page=f"{settings.openrouter_site}/keys/{account.key_name}",
        trouble=None,
        said=None,
    )
    if own.key_of(settings, account) is None:
        out.trouble = "disconnected"
        out.said = "We've lost the key to your account. Connect it again."
    elif gone := next((each for each in chosen.values() if each.gone), None):
        out.trouble = "nobody"
        out.said = in_words(gone.title, out.trouble)
    elif last and last.status != "ok" and last.created_at > account.connected_at:
        titles = {each.name: each.title for each in chosen.values()}
        out.trouble = trouble_with(last.status, last.error)
        out.said = in_words(titles.get(last.model, "Your model"), out.trouble)
    return out


@router.get("/choices")
async def read_choices(
    user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> ModelChoicesOut:
    return await now_for(session, settings, user)


@router.put("/choices/{kind}", responses={**NONE, **NOT_NOW, **_DOWN})
async def pick_model(
    kind: Kind,
    body: ModelPickIn,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
    catalog: CatalogDep,
) -> ModelChoicesOut:
    """It's asked first from now on. The shared ones still answer when it can't. One that they
    have anywhere but at OpenRouter gets a question to begin with, so that we know how it wants
    to be asked."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    with in_plain_words():
        refused = await refused_by(session, user.id)
        shared = own.usual(settings, kind, refused)
        chosen = (
            await found_there(session, settings, user.id, kind, body, catalog)
            if body.at and body.name
            else await _found(body, shared, catalog)
        )
        await own.choose(session, user.id, kind, chosen)
    return await now_for(session, settings, user)


async def _found(wanted: ModelPickIn, shared: list[Model], catalog: Catalog) -> Chosen | None:
    if wanted.name is None:
        return None
    if wanted.own:
        listed = await catalog.find(wanted.name)
        if listed is None:
            raise own.NoSuchModel
        return Chosen.from_list(listed)
    for model in shared:
        if model.short_name == wanted.name:
            return Chosen(name=model.short_name, title=model.title)
    raise own.NoSuchModel


@router.put("/companies/{company}")
async def let_company_read(
    company: Shared,
    body: ModelCompanyIn,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
) -> ModelChoicesOut:
    """Whether the models that a company runs may read anything of theirs."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await own.let_read(session, settings, user.id, company, yes=body.allowed)
    return await now_for(session, settings, user)


@router.get("/offered", responses=_DOWN)
async def list_offered(user: CurrentUserDep, catalog: CatalogDep) -> OfferOut:
    """What an own account can be used for: models that somebody runs without keeping what they
    read."""
    with in_plain_words():
        models = await catalog.models()
    first, cheap, free = strongest(models), best_for_its_price(models), best_free(models)
    return OfferOut(
        models=[
            OfferedModelOut(
                name=each.name,
                title=each.title,
                maker=each.maker,
                strength=each.strength,
                free=each.free,
                to_read=each.to_read,
                to_write=each.to_write,
                costs={kind: round(each.costs(kind), 5) for kind in KINDS},
            )
            for each in models
        ],
        strongest=first.name if first else None,
        best_for_its_price=cheap.name if cheap else None,
        best_free=free.name if free else None,
        strict=all(each.only for each in models),
    )


# Their account


@router.post("/account", responses={**NOT_NOW, **_DOWN})
async def connect_account(
    body: ConnectIn, user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> ModelChoicesOut:
    """Trade what OpenRouter sent back with them for a key of ours to their account."""
    if not can_seal(settings):
        raise ApiError(503, "not_set_up", "This server can't keep a key safe yet.")
    await repositories.get_or_create_profile(session, user.id, user.email)
    await session.commit()
    with in_plain_words():
        key = await openrouter.key_for_code(settings, body.code, body.verifier)
    await own.connect(session, settings, user.id, key)
    return await now_for(session, settings, user)


@router.get("/account", responses={**NONE, **NOT_NOW, **_DOWN})
async def read_account(
    user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> CreditOut:
    """What it was used for, as OpenRouter says."""
    account = await own.account_of(session, user.id)
    key = own.key_of(settings, account) if account else None
    if key is None:
        raise ApiError(404, "not_found", "There's no account connected.")
    await session.commit()
    with in_plain_words():
        return CreditOut.model_validate(await openrouter.read_credit(settings, key))


@router.delete("/account")
async def disconnect_account(
    user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> ModelChoicesOut:
    """Forget the key. It stays in their account at OpenRouter until they delete it there."""
    await own.disconnect(session, user.id)
    return await now_for(session, settings, user)


# Accounts anywhere else


@router.get("/places")
async def list_places(user: CurrentUserDep) -> ModelProvidersOut:
    """Where they may have an account. Anyone else can be reached by the address."""
    return ModelProvidersOut(
        providers=[ModelProviderOut.model_validate(each) for each in PROVIDERS]
    )


@router.post("/connections", responses=NOT_NOW)
async def connect_place(
    body: ModelConnectionIn, user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> ModelChoicesOut:
    """Keep a key, once the place it's for has accepted it."""
    if not can_seal(settings):
        raise ApiError(503, "not_set_up", "This server can't keep a key safe yet.")
    await repositories.get_or_create_profile(session, user.id, user.email)
    await session.commit()
    model_places.count_one(user.id)
    place, row = await model_places.reach(session, settings, user.id, body)
    row.sealed_key = connections.lock(settings, place.key, user.id)
    with in_plain_words():
        await connections.add(session, row)
    return await now_for(session, settings, user)


@router.put("/connections/{connection_id}", responses={**NONE, **NOT_NOW})
async def change_key(
    connection_id: uuid.UUID,
    body: ModelKeyIn,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
) -> ModelChoicesOut:
    """A new key in place of the old one. What goes through the connection stays as it is."""
    row = await _theirs(session, user, connection_id)
    await session.commit()
    model_places.count_one(user.id)
    await model_places.try_key(session, settings, row, body.key)
    row.sealed_key = connections.lock(settings, model_places.read_key(body.key), user.id)
    row.connected_at = datetime.now(UTC)
    await session.commit()
    return await now_for(session, settings, user)


@router.delete("/connections/{connection_id}", responses=NONE)
async def disconnect_place(
    connection_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> ModelChoicesOut:
    """Forget the key, and leave to us what went through it. It stays in their account there until
    they delete it."""
    await _theirs(session, user, connection_id)
    await own.leave(session, user.id, connection_id)
    return await now_for(session, settings, user)


@router.get("/connections/{connection_id}/models", responses={**NONE, **NOT_NOW})
async def list_connected(
    connection_id: uuid.UUID,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
    catalog: CatalogDep,
) -> ConnectedModelsOut:
    """What they can use there. Some places don't say, and then the name has to be typed."""
    row = await _theirs(session, user, connection_id)
    await session.commit()
    model_places.count_one(user.id)
    with in_plain_words():
        found, strongest_there = await model_places.models_there(session, settings, row, catalog)
    return ConnectedModelsOut(
        models=[
            ConnectedModelOut(name=each.name, title=each.title, strength=strength)
            for each, strength in found
        ],
        strongest=strongest_there,
    )


async def _theirs(
    session: SessionDep, user: CurrentUser, connection_id: uuid.UUID
) -> ModelConnection:
    row = await connections.find(session, user.id, connection_id)
    if row is None:
        raise ApiError(404, "not_found", "That account isn't connected any more.")
    return row
