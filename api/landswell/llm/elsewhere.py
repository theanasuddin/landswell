"""Asking models in accounts that people have somewhere, at whichever address they gave us.

They tell us where to send a question, so the same care is due as with a page that someone points
us to: only https, only public addresses, no redirects, and no answer without an end. And since no
two of them take quite the same question, the first one that's refused is put differently until it
isn't. What that taught us is kept with the model, so that the next question goes through at once.
"""

import json
import re
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import httpcore
import httpx
from pydantic import BaseModel

from landswell.core.outside import CannotOpen, PublicOnly
from landswell.llm.formats import (
    PATHS,
    Json,
    Learner,
    Manners,
    Message,
    NoAnswer,
    Question,
    Said,
    as_message,
    body_of,
    read,
)
from landswell.llm.places import Place
from landswell.llm.providers import Model, ModelError, Reply, after_a_failure, refusal
from landswell.llm.schema import read_answer, strict_schema
from landswell.llm.trouble import trouble_with
from landswell.sources.base import USER_AGENT

MOST_BYTES = 5_000_000
MOST_TRIES = 9
LIST_SECONDS = 20.0
LEARN_SECONDS = 100.0
# More than any question of ours asks for, so that a model with less room says so now.
_ROOM = 12_000
_MOST_MODELS = 500


@dataclass(frozen=True)
class _Back:
    """What a server answered."""

    status_code: int
    headers: Mapping[str, str]
    content: bytes

    @property
    def text(self) -> str:
        return self.content.decode(errors="replace")

    def json(self) -> Any:
        return json.loads(self.content)


async def _send(
    place: Place, path: str, headers: dict[str, str], body: Json | None, seconds: float
) -> _Back:
    """Raises CannotOpen when nobody can go there, and ModelError when nothing came back."""
    url = httpx.URL(f"{place.address}{path}")
    if url.scheme != "https":
        raise CannotOpen("not_public", "That isn't the address of a public server.")
    sent = None if body is None else json.dumps(body).encode()
    extensions = {"timeout": {"connect": 10.0, "read": seconds, "write": 20.0, "pool": 5.0}}
    try:
        async with (
            httpcore.AsyncConnectionPool(network_backend=PublicOnly()) as pool,
            pool.stream(
                "GET" if body is None else "POST",
                str(url),
                headers=[
                    ("Host", url.netloc.decode()),
                    ("User-Agent", USER_AGENT),
                    ("Accept", "application/json"),
                    ("Content-Type", "application/json"),
                    *([("Content-Length", str(len(sent)))] if sent else []),
                    *headers.items(),
                ],
                content=sent,
                extensions=extensions,
            ) as answer,
        ):
            content = bytearray()
            async for piece in answer.aiter_stream():
                content += piece
                if len(content) > MOST_BYTES:
                    raise ModelError("bad_answer", "The response has no end")
            said = {
                name.decode("latin-1").lower(): value.decode("latin-1")
                for name, value in answer.headers
            }
            return _Back(answer.status, said, bytes(content))
    except httpcore.TimeoutException as exc:
        raise ModelError("timeout", "No answer in time", retry_at=after_a_failure()) from exc
    except (httpcore.NetworkError, httpcore.ProtocolError, httpcore.ProxyError) as exc:
        raise ModelError("unavailable", type(exc).__name__, retry_at=after_a_failure()) from exc


# Questions


async def ask(
    place: Place, manners: Manners, question: Question, *, seconds: float
) -> tuple[Said, Manners]:
    """One question to one model, put differently as long as it's refused. Returns the way it was
    taken too. Raises ModelError."""
    learner = Learner(place.speaks, manners)
    ends = time.monotonic() + seconds
    tries = 0
    while True:
        tries += 1
        speaks = learner.speaks
        body = body_of(speaks, question, learner.manners)
        left = max(ends - time.monotonic(), 1.0)
        try:
            back = await _send(place, PATHS[speaks], place.headers(speaks), body, left)
        except CannotOpen as exc:
            raise ModelError("unavailable", str(exc), retry_at=after_a_failure()) from exc
        if back.status_code == 200:
            return _read(speaks, back), learner.manners
        failure = refusal("own", back)
        if tries == MOST_TRIES or not _is_about_the_way(failure) or not learner.learn(str(failure)):
            raise failure


def _read(speaks: Any, back: _Back) -> Said:
    try:
        payload = back.json()
        if not isinstance(payload, dict):
            raise NoAnswer("The response isn't an object")
        said = read(speaks, payload)
    except ValueError as exc:
        raise ModelError("bad_answer", str(exc)[:200]) from exc
    if said.stopped == "filtered":
        raise ModelError("refused", "A filter stopped the answer")
    return said


_TOO_LONG = re.compile(
    r"context[ _](?:length|window|size)|prompt is too long|too many tokens", re.I
)
_NO_SUCH_PAGE = re.compile(r"v1/responses", re.I)


def _is_about_the_way(failure: ModelError) -> bool:
    """Whether the question may go through when it's put differently."""
    said = str(failure)
    if _TOO_LONG.search(said):
        return False
    if failure.status == "too_large":
        # Some count the room for an answer as if it were used.
        return True
    if failure.status == "refused":
        return bool(_NO_SUCH_PAGE.search(said))
    about_it = trouble_with(failure.status, said, elsewhere=True)
    return failure.not_accepted and about_it == "failed"


async def complete(
    model: Model,
    *,
    system: str,
    user: str,
    schema: Json | None,
    max_output: int,
    temperature: float = 0,
    seconds: float,
) -> Reply:
    """As `landswell.llm.providers.complete`, for a model in someone's own account."""
    assert model.at is not None
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    room = max_output + model.thinks
    question = Question(model.name, messages, room, schema, temperature)
    said, _ = await ask(model.at, model.manners, question, seconds=seconds)
    if said.stopped:
        raise ModelError("bad_answer", "The answer was cut off")
    return Reply(said.text, said.input_tokens, said.output_tokens)


# Getting to know a model


class CannotDo(Exception):
    """A model that answers, and still is no use here. The message is shown to people."""


class _Town(BaseModel):
    town: str
    people: int


_FORM = (
    "You take facts out of a text and put them in the form you're asked for.",
    "Tampere is a town in Finland with about 260,000 people.",
)
_TOOL: Json = {
    "type": "function",
    "function": {
        "name": "count_people",
        "description": "How many people live in a town. Call it before you name a number.",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {"town": {"type": "string", "description": "The town's name"}},
            "required": ["town"],
            "additionalProperties": False,
        },
    },
}


async def learn(place: Place, name: str, title: str, *, tools: bool) -> Manners:
    """How a model wants to be asked, from a question or two with made-up facts. `tools` is for
    the agent, which does everything by calling them. Raises ModelError and CannotDo."""
    ends = time.monotonic() + LEARN_SECONDS
    system, user = _FORM
    question = Question(name, _opening(system, user), _ROOM, strict_schema(_Town), temperature=0.6)
    said, manners = await ask(place, Manners(), question, seconds=LEARN_SECONDS)
    try:
        read_answer(said.text, _Town)
    except ValueError:
        raise CannotDo(
            f"{title} answers, but it doesn't keep to the form that we need to read its answers. "
            "Try a larger model."
        ) from None
    if not tools:
        return manners
    talk = _opening("Answer in one sentence.", "How many people live in Tampere?")
    question = Question(name, talk, _ROOM, temperature=0, tools=[_TOOL])
    said, manners = await ask(place, manners, question, seconds=max(ends - time.monotonic(), 10))
    if not said.calls or said.calls[0].name != "count_people":
        raise CannotDo(
            f"{title} doesn't use the tools it's given, and the agent does everything with "
            "tools. Try another model for it."
        )
    found = [
        {"role": "tool", "tool_call_id": call.id, "content": "262,000 in 2026"}
        for call in said.calls
    ]
    question = Question(
        name, [*talk, as_message(said), *found], _ROOM, temperature=0, tools=[_TOOL], calls=False
    )
    _, manners = await ask(place, manners, question, seconds=max(ends - time.monotonic(), 10))
    return manners


def _opening(system: str, user: str) -> list[Message]:
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


# What there is


@dataclass(frozen=True)
class Found:
    name: str
    title: str


# Most also list what they have for pictures, sound and search.
_NOT_FOR_TEXT = re.compile(
    r"embed|rerank|whisper|tts|speech|audio|voice|transcri|realtime|\blive\b|image|dall-?e|sora|"
    r"video|veo|imagen|lyria|flux|diffusion|moderation|guard|safety|ocr|vision-preview|aqa|"
    r"davinci|babbage|instruct-0914|computer-use|robotics|deep-research|search-(?:api|preview)|"
    r"\bparse\b|bge-|e5-|reward|translate",
    re.I,
)
_TEXT = {"text", "chat", "language", "chat.completions", "text-generation", "responses"}


async def list_models(place: Place) -> list[Found]:
    """What the account has for writing, the newest first where it says when they came. Raises
    ModelError and CannotOpen."""
    path = "/models?limit=1000" if place.speaks == "messages" else "/models"
    back = await _send(place, path, place.headers(), None, LIST_SECONDS)
    if back.status_code != 200:
        raise refusal("own", back)
    try:
        payload = back.json()
    except ValueError as exc:
        raise ModelError("bad_answer", "The response isn't JSON") from exc
    rows = payload if isinstance(payload, list) else None
    if isinstance(payload, dict):
        rows = payload.get("data") or payload.get("models") or []
    if not isinstance(rows, list):
        raise ModelError("bad_answer", "The response isn't a list")
    return _for_writing(rows)


def _for_writing(rows: Sequence[Any]) -> list[Found]:
    found: dict[str, tuple[str, Found]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("id") or row.get("name") or "").removeprefix("models/")
        kind = row.get("type")
        if not name or len(name) > 200 or _NOT_FOR_TEXT.search(name):
            continue
        if isinstance(kind, str) and kind not in _TEXT | {"model", "base", "fine-tuned"}:
            continue
        title = str(row.get("display_name") or name)[:120]
        found.setdefault(name, (_when(row), Found(name, title)))
    there = sorted(found.values(), key=lambda each: each[1].name)
    there.sort(key=lambda each: each[0], reverse=True)
    return [each for _, each in there][:_MOST_MODELS]


def _when(row: Mapping[str, Any]) -> str:
    """When it came, so that it can be sorted. Some say it as a number and some as a day, but
    never both in one list."""
    said = row.get("created") or row.get("created_at") or ""
    return f"{int(said):012d}" if isinstance(said, int | float) else str(said)
