"""Signs that nobody typed and nobody sees.

The zero character and halves of an emoji come along when someone copies from a broken file, or
tries what breaks an app. Postgres refuses both, so a text with one in it couldn't be saved. We
leave them out of every request.
"""

import json
import re
from contextlib import suppress
from typing import Any

from starlette.datastructures import UploadFile
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Only these can be hidden in JSON: as they are, they wouldn't be JSON or UTF-8.
_HIDDEN = re.compile(rb"\\u(?:0000|[dD][89a-fA-F])")
_NO_WORDS = re.compile("[\0\ud800-\udfff]")
# Hyphens and breaks that only show at the end of a line, marks for the direction of a text, and a
# second alphabet of letters without a shape. They split words for a search, and could tell a
# model something that the person beside it can't read. What joins two emojis into one may stay.
_INVISIBLE = re.compile(
    "[\u00ad\u061c\u180e\u200b\u200c\u200e\u200f\u202a-\u202e\u2060-\u206f\ufeff"
    "\U000e0000-\U000e0fff]|\u200d(?![\u2600-\u27bf\U0001f000-\U0001faff])"
)
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_FOLDERS = re.compile(r"[\\/]")


def without_invisible(text: str) -> str:
    return _INVISIBLE.sub("", text)


def base_name(name: str) -> str:
    """What a file is called, without its folders and with only what can be seen."""
    base = _FOLDERS.split(clean(name))[-1]
    return " ".join(without_invisible(_CONTROL.sub("", base)).split())


def name_of(file: UploadFile) -> str:
    return base_name(file.filename or "")


class CleanWords:
    """Inside everything that answers, and before anything that reads."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            # In place, because those further out read what the ones further in leave there.
            scope["path"] = clean(scope["path"])
            scope["query_string"] = scope["query_string"].replace(b"%00", b"")
            if _is_json(scope):
                receive = _cleaned(receive)
        await self.app(scope, receive, send)


def clean(found: Any) -> Any:
    """The same without them, however deep they are."""
    if isinstance(found, str):
        return _NO_WORDS.sub("", found)
    if isinstance(found, list):
        return [clean(each) for each in found]
    if isinstance(found, dict):
        return {clean(name): clean(each) for name, each in found.items()}
    return found


def _is_json(scope: Scope) -> bool:
    return any(
        name == b"content-type" and value.partition(b";")[0].strip().lower().endswith(b"json")
        for name, value in scope["headers"]
    )


def _cleaned(receive: Receive) -> Receive:
    """Passes on what comes in, all in one piece if something in it has to go."""
    done = False

    async def whole() -> Message:
        nonlocal done
        message = await receive()
        if done or message["type"] != "http.request":
            return message
        parts = [message.get("body", b"")]
        while message.get("more_body"):
            message = await receive()
            if message["type"] != "http.request":
                return message
            parts.append(message.get("body", b""))
        done = True
        body = b"".join(parts)
        if _HIDDEN.search(body):
            # If it isn't JSON after all, whoever reads it says so.
            with suppress(ValueError, RecursionError):
                body = json.dumps(clean(json.loads(body))).encode()
        return {"type": "http.request", "body": body, "more_body": False}

    return whole
