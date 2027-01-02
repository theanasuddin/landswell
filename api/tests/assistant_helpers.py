"""A made-up assistant that someone connects, which does by hand what Claude does."""

import base64
import hashlib
import json
import uuid
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import httpx

SITE = "http://localhost:3000"
ADDRESS = f"{SITE}/mcp"
ABOUT = "https://helper.example.com/oauth/about.json"
BACK = "https://helper.example.com/callback"
VERIFIER = "a-long-word-that-only-the-assistant-knows-until-it-has-its-code"
NEWEST, OLDER = "2026-07-28", "2025-11-25"


def about(**more: Any) -> dict[str, Any]:
    """What it says about itself on its own site."""
    return {"client_id": ABOUT, "client_name": "Helper", "redirect_uris": [BACK]} | more


def challenge(verifier: str = VERIFIER) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def wish(**more: Any) -> dict[str, Any]:
    """What it puts into the address of our page."""
    return {
        "client_id": ABOUT,
        "redirect_uri": BACK,
        "response_type": "code",
        "code_challenge": challenge(),
        "code_challenge_method": "S256",
        "state": "where we were",
        "resource": ADDRESS,
    } | more


def brought(url: str) -> dict[str, str]:
    """What the person comes back with."""
    return dict(parse_qsl(urlsplit(url).query))


@dataclass
class Helper:
    client: httpx.AsyncClient
    # The person, signed in on our page.
    person: dict[str, str]
    keys: dict[str, Any] = field(default_factory=dict)

    async def asks(self, **more: Any) -> httpx.Response:
        return await self.client.post("/assistants/asked", json=wish(**more), headers=self.person)

    async def answered(self, **more: Any) -> httpx.Response:
        said = {"let_in": True, "may_change": True} | wish(**more)
        return await self.client.post("/assistants/answered", json=said, headers=self.person)

    async def code(self, **more: Any) -> str:
        answer = await self.answered(**more)
        assert answer.status_code == 200, answer.text
        return brought(answer.json()["url"])["code"]

    async def swaps(self, **form: str) -> httpx.Response:
        return await self.client.post("/oauth/token", data=form)

    async def swaps_code(self, code: str, **more: str) -> httpx.Response:
        form = {
            "grant_type": "authorization_code", "code": code, "redirect_uri": BACK,
            "client_id": ABOUT, "code_verifier": VERIFIER, "resource": ADDRESS,
        } | more  # fmt: skip
        return await self.swaps(**form)

    async def refreshes(self, key: str, **more: str) -> httpx.Response:
        form = {"grant_type": "refresh_token", "refresh_token": key, "client_id": ABOUT} | more
        return await self.swaps(**form)

    async def connects(self, **more: Any) -> "Helper":
        answer = await self.swaps_code(await self.code(**more))
        assert answer.status_code == 200, answer.text
        self.keys = answer.json()
        return self

    async def sends(self, method: str, **params: Any) -> httpx.Response:
        """One message in the newest version of the protocol."""
        about_it = {
            "io.modelcontextprotocol/protocolVersion": NEWEST,
            "io.modelcontextprotocol/clientInfo": {"name": "Helper", "version": "1"},
            "io.modelcontextprotocol/clientCapabilities": {},
        }
        message = {
            "jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": method,
            "params": {"_meta": about_it} | params,
        }  # fmt: skip
        headers = {
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": NEWEST,
            "Mcp-Method": method,
        }
        if name := params.get("name"):
            headers["Mcp-Name"] = name
        if key := self.keys.get("access_token"):
            headers["Authorization"] = f"Bearer {key}"
        return await self.client.post("/mcp", json=message, headers=headers)

    async def gets(self, method: str, **params: Any) -> Any:
        answer = await self.sends(method, **params)
        assert answer.status_code == 200, answer.text
        return answer.json()["result"]

    async def tools(self) -> dict[str, Any]:
        return {tool["name"]: tool for tool in (await self.gets("tools/list"))["tools"]}

    async def uses(self, tool: str, **sent: Any) -> str:
        said = await self.gets("tools/call", name=tool, arguments=sent)
        assert not said.get("isError"), json.dumps(said)
        return said["content"][0]["text"]

    async def fails(self, tool: str, **sent: Any) -> str:
        said = await self.gets("tools/call", name=tool, arguments=sent)
        assert said["isError"], json.dumps(said)
        return said["content"][0]["text"]
