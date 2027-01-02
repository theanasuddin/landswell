"""The three ways to put a question to a model: OpenAI's chat format, which nearly everyone takes,
its newer Responses, and Anthropic's Messages.

The rest of the app knows one of them. A question is written as messages of the chat format, and
here it's put into the words of the others, and their answers back into ours. Models also differ in
what they let you ask for. Some don't take a temperature, some can't keep to a schema, and each says
so in its own words when it turns a question down. `Manners` has what we've learned about one of
them, and `learn` makes the next guess from such a refusal.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

Speaks = Literal["chat", "responses", "messages"]
PATHS: dict[Speaks, str] = {
    "chat": "/chat/completions",
    "responses": "/responses",
    "messages": "/messages",
}
# What a question can do without.
Extra = Literal["effort", "temperature", "parallel", "strict", "store"]
type Message = dict[str, Any]
type Json = dict[str, Any]


class Manners(BaseModel):
    """How a model wants to be asked. What isn't said here is as with most."""

    model_config = ConfigDict(frozen=True)

    # The format, when it's another than its place usually speaks.
    speaks: Speaks | None = None
    # What the longest answer is called, in the chat format.
    limit: Literal["max_completion_tokens", "max_tokens"] = "max_completion_tokens"
    # How it keeps to a form: it follows a schema, it writes JSON of any kind, or it only does
    # what the words tell it.
    shape: Literal["schema", "json", "words"] = "schema"
    # A little thought is enough for what we ask.
    effort: str = "low"
    # What it turns down.
    without: tuple[Extra, ...] = ()
    # The longest answer it can be asked for.
    most: int | None = None
    # How much it reads and writes at once, in tokens, where the person decides that.
    context: int | None = None

    def less(self, extra: Extra) -> "Manners":
        return self.model_copy(update={"without": (*self.without, extra)})


@dataclass(frozen=True)
class Question:
    model: str
    # As in OpenAI's chat format, the calls of tools and their results included.
    messages: Sequence[Message]
    # The longest answer, thinking included.
    room: int
    schema: Json | None = None
    temperature: float | None = None
    # As in the chat format.
    tools: Sequence[Json] = ()
    # Whether it may still call one. When it can't, they stay in the question all the same.
    calls: bool = True


@dataclass(frozen=True)
class Call:
    id: str
    name: str
    # JSON, as the model wrote it.
    arguments: str
    # Gemini signs its calls and wants the signature back.
    extra: Json | None = None


@dataclass(frozen=True)
class Said:
    text: str
    calls: tuple[Call, ...] = ()
    # What it thought, which a few want to see again when the conversation goes on.
    thought: str = ""
    thinking: tuple[Json, ...] = ()
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    # Why there's no more of it.
    stopped: Literal["cut_off", "filtered"] | None = None


class NoAnswer(ValueError):
    """What came back isn't an answer in this format."""


def body_of(speaks: Speaks, question: Question, manners: Manners) -> Json:
    room = min(question.room, manners.most or question.room)
    messages = list(question.messages)
    if question.schema and (manners.shape != "schema" or speaks == "chat"):
        # Many say that they keep to a schema and don't.
        messages = _with_schema(messages, question.schema)
    write = {"chat": _chat, "responses": _responses, "messages": _messages}[speaks]
    return write(question, messages, manners, room)


def _with_schema(messages: list[Message], schema: Json) -> list[Message]:
    said = (
        "\n\nAnswer with one JSON object and nothing else. It must match this JSON schema:\n"
        + json.dumps(schema, separators=(",", ":"))
    )
    first, *others = messages
    return [{**first, "content": f"{first['content']}{said}"}, *others]


def _chat(question: Question, messages: list[Message], manners: Manners, room: int) -> Json:
    # A message that only calls a tool has no text, and a few won't take a null there.
    messages = [each if each.get("content") else {**each, "content": ""} for each in messages]
    body: Json = {"model": question.model, "messages": messages, manners.limit: room}
    if "effort" not in manners.without:
        body["reasoning_effort"] = manners.effort
    if question.temperature is not None and "temperature" not in manners.without:
        body["temperature"] = question.temperature
    if question.schema and manners.shape != "words":
        shape = {"name": "answer", "strict": True, "schema": question.schema}
        body["response_format"] = (
            {"type": "json_schema", "json_schema": shape}
            if manners.shape == "schema"
            else {"type": "json_object"}
        )
    if question.tools:
        body["tools"] = [_tool(tool, manners) for tool in question.tools]
        body["tool_choice"] = "auto" if question.calls else "none"
        if "parallel" not in manners.without:
            body["parallel_tool_calls"] = False
    return body


def _tool(tool: Json, manners: Manners) -> Json:
    if "strict" not in manners.without:
        return tool
    function = {key: value for key, value in tool["function"].items() if key != "strict"}
    return {**tool, "function": function}


def _responses(question: Question, messages: list[Message], manners: Manners, room: int) -> Json:
    system = [each["content"] for each in messages if each["role"] == "system"]
    body: Json = {
        "model": question.model,
        "instructions": "\n\n".join(system),
        "input": [item for each in messages for item in _as_items(each)],
        "max_output_tokens": room,
    }
    if "store" not in manners.without:
        # They keep what they answered for a month otherwise.
        body["store"] = False
    if "effort" not in manners.without:
        body["reasoning"] = {"effort": manners.effort}
    if question.temperature is not None and "temperature" not in manners.without:
        body["temperature"] = question.temperature
    if question.schema and manners.shape != "words":
        shape = {"type": "json_schema", "name": "answer", "strict": True, "schema": question.schema}
        body["text"] = {"format": shape if manners.shape == "schema" else {"type": "json_object"}}
    if question.tools:
        tools = [_tool(tool, manners)["function"] for tool in question.tools]
        body["tools"] = [{"type": "function", **tool} for tool in tools]
        body["tool_choice"] = "auto" if question.calls else "none"
        if "parallel" not in manners.without:
            body["parallel_tool_calls"] = False
    return body


def _as_items(message: Message) -> list[Json]:
    """A message of the chat format as Responses wants it."""
    role, content = message["role"], message.get("content")
    if role == "system":
        return []
    if role == "tool":
        return [
            {
                "type": "function_call_output",
                "call_id": message["tool_call_id"],
                "output": _words(content),
            }
        ]
    items: list[Json] = [{"role": role, "content": _words(content)}] if content else []
    for call in message.get("tool_calls") or ():
        function = call["function"]
        items.append({"type": "function_call", "call_id": call["id"], **_named(function)})
    return items


def _named(function: Json) -> Json:
    return {"name": function["name"], "arguments": function["arguments"] or "{}"}


def _messages(question: Question, messages: list[Message], manners: Manners, room: int) -> Json:
    system = [each["content"] for each in messages if each["role"] == "system"]
    body: Json = {
        "model": question.model,
        "system": "\n\n".join(system),
        "messages": _turns(messages),
        "max_tokens": room,
    }
    # It takes no temperature any more.
    how: Json = {} if "effort" in manners.without else {"effort": manners.effort}
    if question.schema and manners.shape == "schema":
        how["format"] = {"type": "json_schema", "schema": question.schema}
    if how:
        body["output_config"] = how
    if question.tools:
        body["tools"] = [
            {
                "name": tool["function"]["name"],
                "description": tool["function"].get("description") or "",
                "input_schema": tool["function"]["parameters"],
            }
            for tool in question.tools
        ]
        one = {} if "parallel" in manners.without else {"disable_parallel_tool_use": True}
        body["tool_choice"] = {"type": "auto", **one} if question.calls else {"type": "none"}
    return body


def _turns(messages: Sequence[Message]) -> list[Json]:
    """Messages has two sides that take turns. What a tool found is said by the person's side."""
    turns: list[Json] = []
    for message in messages:
        role, content = message["role"], message.get("content")
        if role == "system":
            continue
        if role == "tool":
            blocks: list[Json] = [
                {
                    "type": "tool_result",
                    "tool_use_id": message["tool_call_id"],
                    "content": _words(content),
                }
            ]
        else:
            blocks = [*(message.get("thinking_blocks") or ())]
            if words := _words(content):
                blocks.append({"type": "text", "text": words})
            for call in message.get("tool_calls") or ():
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": call["id"],
                        "name": call["function"]["name"],
                        "input": _object(call["function"]["arguments"]),
                    }
                )
        side = "assistant" if role == "assistant" else "user"
        if not blocks:
            continue
        if turns and turns[-1]["role"] == side:
            turns[-1]["content"] += blocks
        else:
            turns.append({"role": side, "content": blocks})
    return turns


def _words(content: Any) -> str:
    """The text of a message, which can come in parts."""
    if content is None or isinstance(content, str):
        return content or ""
    return "\n".join(part["text"] for part in content if part.get("text"))


def _object(arguments: str) -> Json:
    try:
        found = json.loads(arguments or "{}")
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


# Reading what comes back


def read(speaks: Speaks, payload: Json) -> Said:
    """Raises NoAnswer."""
    try:
        return {"chat": _from_chat, "responses": _from_responses, "messages": _from_messages}[
            speaks
        ](payload)
    except (KeyError, IndexError, TypeError, AttributeError, ValueError) as exc:
        raise NoAnswer(f"No answer in it: {type(exc).__name__}") from exc


def _from_chat(payload: Json) -> Said:
    choice = payload["choices"][0]
    message, why = choice["message"], choice.get("finish_reason")
    usage = payload.get("usage") or {}
    calls = [
        Call(
            each.get("id") or f"call_{at}",
            each["function"]["name"],
            _as_json(each["function"]),
            each.get("extra_content"),
        )
        for at, each in enumerate(message.get("tool_calls") or ())
    ]
    return Said(
        text=_words(message.get("content")),
        calls=tuple(calls),
        thought=_words(message.get("reasoning_content")),
        input_tokens=_number(usage.get("prompt_tokens")),
        cached_tokens=_number((usage.get("prompt_tokens_details") or {}).get("cached_tokens")),
        output_tokens=_number(usage.get("completion_tokens")),
        stopped={"length": "cut_off", "content_filter": "filtered"}.get(why),  # type: ignore[arg-type]
    )


def _as_json(function: Json) -> str:
    """Ollama and a few others send an object in place of its text."""
    sent = function.get("arguments")
    return sent if isinstance(sent, str) else json.dumps(sent or {})


def _from_responses(payload: Json) -> Said:
    texts: list[str] = []
    calls: list[Call] = []
    for item in payload["output"]:
        if item["type"] == "message":
            texts += [part["text"] for part in item["content"] if part["type"] == "output_text"]
        elif item["type"] == "function_call":
            calls.append(Call(item["call_id"], item["name"], _as_json(item)))
    why = (payload.get("incomplete_details") or {}).get("reason")
    usage = payload.get("usage") or {}
    return Said(
        text="".join(texts),
        calls=tuple(calls),
        input_tokens=_number(usage.get("input_tokens")),
        cached_tokens=_number((usage.get("input_tokens_details") or {}).get("cached_tokens")),
        output_tokens=_number(usage.get("output_tokens")),
        stopped={"max_output_tokens": "cut_off", "content_filter": "filtered"}.get(why),  # type: ignore[arg-type]
    )


_THINKING = ("thinking", "redacted_thinking")


def _from_messages(payload: Json) -> Said:
    blocks = payload["content"]
    usage = payload.get("usage") or {}
    cached = _number(usage.get("cache_read_input_tokens"))
    why = payload.get("stop_reason")
    return Said(
        text="".join(block["text"] for block in blocks if block["type"] == "text"),
        calls=tuple(
            Call(block["id"], block["name"], json.dumps(block.get("input") or {}))
            for block in blocks
            if block["type"] == "tool_use"
        ),
        thinking=tuple(block for block in blocks if block["type"] in _THINKING),
        input_tokens=_number(usage.get("input_tokens")) + cached,
        cached_tokens=cached,
        output_tokens=_number(usage.get("output_tokens")),
        stopped={"max_tokens": "cut_off", "refusal": "filtered"}.get(why),  # type: ignore[arg-type]
    )


def _number(value: object) -> int:
    return int(value) if isinstance(value, int | float) else 0


def as_message(said: Said) -> Message:
    """An answer as it goes back into the conversation."""
    message: Message = {"role": "assistant", "content": said.text}
    if said.thought:
        message["reasoning_content"] = said.thought
    if said.thinking:
        message["thinking_blocks"] = list(said.thinking)
    if said.calls:
        message["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": call.arguments},
                **({"extra_content": call.extra} if call.extra else {}),
            }
            for call in said.calls
        ]
    return message


# Learning


@dataclass(frozen=True)
class _Sign:
    """What a refusal says when it's about one part of the question."""

    words: re.Pattern[str]
    extra: Extra


_SIGNS = (
    _Sign(re.compile(r"reasoning|effort|thinking", re.I), "effort"),
    _Sign(re.compile(r"temperature", re.I), "temperature"),
    _Sign(re.compile(r"parallel", re.I), "parallel"),
    _Sign(re.compile(r"\bstore\b", re.I), "store"),
    _Sign(re.compile(r"\bstrict\b", re.I), "strict"),
)
_EFFORTS: tuple[str, ...] = ("low", "minimal", "none", "medium", "high")
_SHAPE = re.compile(
    r"response_format|json_schema|json_object|structured|output_config|schema", re.I
)
# "Function tools with reasoning_effort are not supported in /v1/chat/completions. Please use
# /v1/responses instead."
_NEWER = re.compile(r"v1/responses|responses api", re.I)
_LIMIT = re.compile(r"max_completion_tokens", re.I)
# "This model supports at most 4096 completion tokens", "max_tokens: 9000 > 8192".
_TOO_LONG = re.compile(
    r"(?:at most|less than or equal to|maximum[\w ]*|up to|<=|>|limit[\w ]*)\D{0,40}(\d{3,6})", re.I
)
# In which order to give things up when a refusal doesn't say what it's about.
_LESS: tuple[Extra, ...] = ("effort", "strict", "parallel", "store", "temperature")


@dataclass
class Learner:
    """Goes from one refusal to the next until a model takes the question."""

    # What its place speaks.
    usual: Speaks
    manners: Manners = field(default_factory=Manners)

    @property
    def speaks(self) -> Speaks:
        return self.manners.speaks or self.usual

    def learn(self, refusal: str) -> bool:
        """Whether there's another way to ask, now in `manners`."""
        now = self.manners
        if self.speaks == "chat" and now.speaks is None and _NEWER.search(refusal):
            self.manners = now.model_copy(update={"speaks": "responses"})
            return True
        about_length = "token" in refusal.lower() and "context" not in refusal.lower()
        if about_length and now.most is None and (found := _TOO_LONG.search(refusal)):
            self.manners = now.model_copy(update={"most": int(found[1])})
            return True
        if _LIMIT.search(refusal) and self.speaks == "chat" and now.limit != "max_tokens":
            self.manners = now.model_copy(update={"limit": "max_tokens"})
            return True
        for sign in _SIGNS:
            if sign.extra in now.without or not sign.words.search(refusal):
                continue
            if sign.extra == "effort" and (other := self._another_effort(refusal)):
                self.manners = now.model_copy(update={"effort": other})
            else:
                self.manners = now.less(sign.extra)
            return True
        if _SHAPE.search(refusal) and now.shape != "words":
            return self._simpler()
        left: list[Extra] = [extra for extra in _LESS if extra not in now.without]
        if left:
            self.manners = now.less(left[0])
            return True
        return self._simpler()

    def _another_effort(self, refusal: str) -> str | None:
        """One that it names itself: "Supported values are: 'medium', 'high'"."""
        said = re.findall(r"['\"`](\w+)['\"`]", refusal)
        return next(
            (each for each in _EFFORTS if each in said and each != self.manners.effort), None
        )

    def _simpler(self) -> bool:
        now = self.manners
        if now.shape == "words":
            return False
        next_one = "json" if now.shape == "schema" and self.speaks != "messages" else "words"
        self.manners = now.model_copy(update={"shape": next_one})
        return True
