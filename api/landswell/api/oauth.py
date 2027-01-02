"""The door for assistants: how they find out where to ask, how they get a key, and /mcp, where
they use it. All of it is reached through the web app's own address, which passes it on.

What's here follows the Model Context Protocol and OAuth 2.1, so the words in it are theirs.
"""

import base64
import json
import logging
from typing import Any
from urllib.parse import unquote

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.types import Receive, Scope, Send

from landswell.assistants import access, apps
from landswell.assistants.access import ACCESS_LASTS, PREFIX, SCOPES, Keys, NotAllowed, Visitor
from landswell.assistants.apps import WrongApp
from landswell.core.config import SettingsDep
from landswell.core.db import SessionDep
from landswell.core.limits import Limiter, address_of

log = logging.getLogger(__name__)
router = APIRouter(tags=["assistants"], include_in_schema=False)

# Every assistant describes itself once. Someone who does it all day fills up our database.
_described = Limiter(30, 3600)
MOST_SAID = 20_000

RESOURCE = "/.well-known/oauth-protected-resource"


# Where to ask


@router.get(RESOURCE)
@router.get(f"{RESOURCE}/mcp")
async def about_the_door(settings: SettingsDep) -> dict[str, Any]:
    site = settings.web_url
    return {
        "resource": access.address_of(site),
        "resource_name": "Landswell",
        "authorization_servers": [site],
        "scopes_supported": list(SCOPES),
        "bearer_methods_supported": ["header"],
        "resource_documentation": f"{site}/settings#assistants",
        "resource_policy_uri": f"{site}/privacy",
    }


@router.get("/.well-known/oauth-authorization-server")
async def about_keys(settings: SettingsDep) -> dict[str, Any]:
    site = settings.web_url
    return {
        "issuer": site,
        "authorization_endpoint": f"{site}/connect",
        "token_endpoint": f"{site}/oauth/token",
        "registration_endpoint": f"{site}/oauth/register",
        "revocation_endpoint": f"{site}/oauth/revoke",
        "scopes_supported": list(SCOPES),
        "response_types_supported": ["code"],
        "response_modes_supported": ["query"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "token_endpoint_auth_methods_supported": ["none"],
        "revocation_endpoint_auth_methods_supported": ["none"],
        "code_challenge_methods_supported": ["S256"],
        "client_id_metadata_document_supported": True,
        "authorization_response_iss_parameter_supported": True,
    }


# Getting a key


@router.post("/oauth/register", status_code=201)
async def register(request: Request, session: SessionDep) -> Response:
    """For programs that have no page of their own about themselves."""
    if wait := _described.wait_for(address_of(request)):
        said = {"error": "temporarily_unavailable", "error_description": "Try again later."}
        return JSONResponse(said, 429, headers={"Retry-After": str(int(wait) + 1)})
    body = await request.body()
    try:
        said = json.loads(body) if len(body) <= MOST_SAID else None
    except ValueError:
        said = None
    if not isinstance(said, dict):
        return _refused("invalid_client_metadata", "Send a JSON object.")
    try:
        app = await apps.register(session, said)
    except WrongApp as exc:
        return _refused("invalid_redirect_uri", str(exc))
    await session.commit()
    return JSONResponse(
        {
            "client_id": app.id,
            "client_name": app.name,
            "redirect_uris": list(app.returns_to),
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        },
        201,
    )


@router.post("/oauth/token")
async def token(request: Request, session: SessionDep, settings: SettingsDep) -> Response:
    form = {name: value for name, value in (await request.form()).items() if isinstance(value, str)}
    app_id = form.get("client_id") or _name_in_header(request)
    try:
        match form.get("grant_type"):
            case "authorization_code":
                keys = await access.swap_code(
                    session, settings.web_url, code=form.get("code", ""), app_id=app_id or "",
                    return_to=form.get("redirect_uri", ""),
                    verifier=form.get("code_verifier", ""), resource=form.get("resource"),
                )  # fmt: skip
            case "refresh_token":
                refresh = form.get("refresh_token", "")
                keys = await access.swap_refresh(session, refresh=refresh, app_id=app_id)
            case _:
                return _refused("unsupported_grant_type", "We take a code or a refresh token.")
    except NotAllowed as exc:
        return _refused(exc.error, str(exc))
    return JSONResponse(_handed_over(keys))


def _handed_over(keys: Keys) -> dict[str, Any]:
    return {
        "access_token": keys.access,
        "token_type": "Bearer",
        "expires_in": int(ACCESS_LASTS.total_seconds()),
        "refresh_token": keys.refresh,
        "scope": keys.scope,
    }


@router.post("/oauth/revoke")
async def revoke(request: Request, session: SessionDep) -> Response:
    """Always fine, as the standard has it. Whoever has a key may throw it away."""
    form = await request.form()
    if isinstance(key := form.get("token"), str):
        await access.give_up(session, key)
    return Response(status_code=200)


def _refused(error: str, message: str) -> Response:
    return JSONResponse({"error": error, "error_description": message}, 400)


def _name_in_header(request: Request) -> str | None:
    """Some programs send their ID the way others send a name and a password."""
    kind, _, said = request.headers.get("authorization", "").partition(" ")
    if kind.lower() != "basic":
        return None
    try:
        name = base64.b64decode(said, validate=True).decode().partition(":")[0]
    except ValueError:
        return None
    return unquote(name) or None


# Using it


@router.get("/mcp")
async def look_in(request: Request, settings: SettingsDep) -> Response:
    """Someone who opens the address in a browser finds out what it's for."""
    if "text/html" in request.headers.get("accept", ""):
        return RedirectResponse(f"{settings.web_url}/settings#assistants", 303)
    visitor = await _visitor(request)
    return (
        JSONResponse({"error": "method_not_allowed"}, 405, headers={"Allow": "POST"})
        if visitor
        else _locked(settings.web_url)
    )


@router.post("/mcp")
async def use(request: Request, settings: SettingsDep) -> Response:
    visitor = await _visitor(request)
    return Talk(request, visitor) if visitor else _locked(settings.web_url)


async def _visitor(request: Request) -> Visitor | None:
    kind, _, key = request.headers.get("authorization", "").partition(" ")
    if kind.lower() != "bearer" or not key.startswith(PREFIX):
        return None
    async with request.app.state.sessionmaker() as session:
        return await access.who_has(session, key.strip())


def _locked(site: str) -> Response:
    """This is what makes an assistant send the person to our page."""
    how = f'resource_metadata="{site}{RESOURCE}/mcp", scope="{" ".join(SCOPES)}"'
    return JSONResponse(
        {"error": "invalid_token", "error_description": "Connect Landswell to go on."},
        401,
        headers={"WWW-Authenticate": f'Bearer error="invalid_token", {how}'},
    )


class Talk(Response):
    """One message of an assistant, which the protocol's own library reads and answers."""

    def __init__(self, request: Request, visitor: Visitor) -> None:
        super().__init__()
        self._request, self._visitor = request, visitor

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # It takes a second to load, and only assistants need it.
        from landswell.api.assistant_talk import answer

        await answer(self._request.app.state, self._visitor, scope, receive, send)
