"""Our tools, as the Model Context Protocol has them. Its library reads what an assistant sends,
in the newest version of the protocol and in the older ones."""

import logging
import time
from typing import Any

import mcp.types as types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from starlette.types import Receive, Scope, Send

from landswell import SITE, __version__
from landswell.api.problems import in_plain_words
from landswell.assistants.access import CHANGE, LOOK, Visitor
from landswell.assistants.tools import BY_NAME, INSTRUCTIONS, TOOLS, Caller, CannotDo, Tool
from landswell.core.errors import ApiError
from landswell.db.usage import use_one

log = logging.getLogger(__name__)
MOST_BYTES = 1_000_000


async def answer(state: Any, visitor: Visitor, scope: Scope, receive: Receive, send: Send) -> None:
    """One message. Nothing is kept between two of them, so any of our servers can take the next."""

    async def tools(_: Any, __: Any) -> types.ListToolsResult:
        return types.ListToolsResult(
            tools=[_described(tool) for tool in TOOLS if visitor.may_change or not tool.changes]
        )

    async def call(_: Any, asked: types.CallToolRequestParams) -> types.CallToolResult:
        said, went_wrong = await use(state, visitor, asked.name, asked.arguments)
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=said)], is_error=went_wrong
        )

    server: Server[Any] = Server(
        "landswell", version=__version__, title="Landswell", website_url=SITE,
        description="Jobs in software, data and AI, and your applications for them.",
        instructions=INSTRUCTIONS, on_list_tools=tools, on_call_tool=call,
        icons=[types.Icon(src=f"{SITE}/icon.svg", mime_type="image/svg+xml", sizes=["any"])],
    )  # fmt: skip
    manager = StreamableHTTPSessionManager(
        server, json_response=True, stateless=True, max_request_body_size=MOST_BYTES
    )
    async with manager.run():
        await manager.handle_request(scope, receive, send)


def _described(tool: Tool[Any]) -> types.Tool:
    return types.Tool(
        name=tool.name,
        title=tool.title,
        description=tool.about,
        input_schema=tool.schema,
        annotations=types.ToolAnnotations(
            title=tool.title,
            read_only_hint=not tool.changes,
            # A letter's last version stays, and a job can go back to where it was.
            destructive_hint=False,
            open_world_hint=False,
        ),
        _meta={
            "securitySchemes": [
                {"type": "oauth2", "scopes": [LOOK, CHANGE] if tool.changes else [LOOK]}
            ]
        },
    )


async def use(
    state: Any, visitor: Visitor, name: str, sent: dict[str, Any] | None
) -> tuple[str, bool]:
    """What a tool says, and whether it went wrong."""
    tool = BY_NAME.get(name)
    if tool is None:
        return f"There's no tool {name[:60]}.", True
    if tool.changes and not visitor.may_change:
        return (
            "They let you look, but not change anything. They can connect you again on "
            "Landswell's settings page and allow it."
        ), True
    caller = Caller(state.sessionmaker, state.settings, visitor.user_id, visitor.name)
    began = time.monotonic()
    try:
        async with state.sessionmaker() as session:
            counted = await use_one(session, visitor.user_id, "help_assistant")
            await session.commit()
        if not counted:
            return "That's as much as Landswell does for assistants in a day. Go on tomorrow.", True
        with in_plain_words():
            return await tool(caller, sent), False
    except (CannotDo, ApiError) as exc:
        return str(exc), True
    except Exception:
        log.exception("The tool %s for an assistant", name)
        return "That didn't work because of a fault on our side. Go on without it.", True
    finally:
        log.info("%s for an assistant took %.1f s", name, time.monotonic() - began)
