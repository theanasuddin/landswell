"""A made-up company that runs models, in each of the three formats. What a model of its can't take
is in its name, and it says so in the words of the real ones."""

import json
from dataclasses import dataclass, field
from typing import Any

import httpx
import respx

from landswell.llm.formats import Speaks

PATHS: dict[str, Speaks] = {
    "/chat/completions": "chat",
    "/responses": "responses",
    "/messages": "messages",
}
OPENAI = "https://api.openai.com/v1"
ANTHROPIC = "https://api.anthropic.com/v1"
GOOD_KEY = "sk-made-up-for-the-tests"
# What's turned down by a model with this in its name: where it may not be, and the words.
REFUSALS: dict[str, tuple[tuple[str, ...], str]] = {
    "no-effort": (("reasoning_effort", "reasoning", "effort"), "Unrecognized request argument "
                  "supplied: reasoning_effort"),
    "no-heat": (("temperature",), "Unsupported parameter: 'temperature' is not supported with "
                "this model."),
    "old-limit": (("max_completion_tokens",), "Extra inputs are not permitted: "
                  "max_completion_tokens"),
    "no-schema": (("json_schema",), "This response_format type is unavailable now"),
    "no-json": (("json_schema", "json_object", "format"), "response_format is not supported"),
}  # fmt: skip
NEWER = (
    "Function tools with reasoning_effort are not supported in /v1/chat/completions. Please use "
    "/v1/responses instead."
)


def _keys(node: Any) -> set[str]:
    """Everything that's named in a question."""
    if isinstance(node, dict):
        inner = [_keys(value) for key, value in node.items() if key not in ("messages", "input")]
        return set(node).union(*inner)
    if isinstance(node, list):
        return set().union(*map(_keys, node))
    return {node} if isinstance(node, str) else set()


@dataclass
class Company:
    at: str = OPENAI
    key: str | None = GOOD_KEY
    models: list[dict[str, Any]] = field(default_factory=list)
    # What it says, in turn, before it goes on with what fits the question.
    answers: list[str | httpx.Response] = field(default_factory=list)
    asked: list[dict[str, Any]] = field(default_factory=list)
    heads: list[httpx.Headers] = field(default_factory=list)
    paths: list[str] = field(default_factory=list)
    # Which formats there are. The rest is a page that isn't there.
    speaks: tuple[Speaks, ...] = ("chat", "responses", "messages")
    lists: bool = True
    # Calls of its own for the agent: a tool and what it sends.
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def open(self) -> "Company":
        respx.route(url__startswith=self.at).mock(side_effect=self)
        return self

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix(httpx.URL(self.at).path.rstrip("/"))
        self.paths.append(path)
        self.heads.append(request.headers)
        names = ("x-api-key", "x-key", "authorization")
        said = next((request.headers[name] for name in names if name in request.headers), "")
        if self.key and said.removeprefix("Bearer ") != self.key:
            return error(401, "Incorrect API key provided: sk-wro***ong.")
        if path == "/models":
            if not self.lists:
                return httpx.Response(404, json={"detail": "Not Found"})
            return httpx.Response(200, json={"object": "list", "data": self.models})
        speaks = PATHS.get(path)
        if speaks not in self.speaks:
            return httpx.Response(404, json={"detail": "Not Found"})
        body = json.loads(request.content)
        self.asked.append(body)
        if refused := self._refused(speaks, body):
            return refused
        if self.answers:
            answer = self.answers.pop(0)
            if isinstance(answer, httpx.Response):
                return answer
            return _said(speaks, answer, [])
        return self._fitting(speaks, body)

    def _refused(self, speaks: Speaks, body: dict[str, Any]) -> httpx.Response | None:
        name = body["model"]
        if name.startswith("no-such"):
            return error(404, f"The model `{name}` does not exist or you do not have access to it.")
        if "only-responses" in name and speaks == "chat" and body.get("tools"):
            return error(400, NEWER)
        there = _keys(body)
        for what, (where, words) in REFUSALS.items():
            if what in name and there.intersection(where):
                return error(400, words)
        if "short" in name:
            for limit in ("max_completion_tokens", "max_tokens", "max_output_tokens"):
                if body.get(limit, 0) > 4_096:
                    return error(
                        400, f"{limit} is too large: {body[limit]}. This model supports at most "
                        "4096 completion tokens, whereas you provided more.",
                    )  # fmt: skip
        return None

    def _fitting(self, speaks: Speaks, body: dict[str, Any]) -> httpx.Response:
        whole = json.dumps(body)
        may_call = body.get("tool_choice") not in ("none", {"type": "none"})
        if self.calls and body.get("tools") and "count_people" not in whole and may_call:
            return _said(speaks, "", [self.calls.pop(0)])
        if "count_people" in whole and "262,000" not in whole and "no-tools" not in body["model"]:
            return _said(speaks, "", [("count_people", {"town": "Tampere"})])
        if '"people"' in whole or '\\"people\\"' in whole:
            return _said(speaks, "No idea." if "vague" in body["model"] else
                         '{"town": "Tampere", "people": 260000}', [])  # fmt: skip
        return _said(speaks, "It has 262,000 people.", [])


def error(status: int, message: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": message, "type": "x", "code": None}})


def _said(speaks: Speaks, text: str, calls: list[tuple[str, dict[str, Any]]]) -> httpx.Response:
    if speaks == "chat":
        message: dict[str, Any] = {"role": "assistant", "content": text or None}
        if calls:
            message["reasoning_content"] = "I should look."
            message["tool_calls"] = [
                {
                    "id": f"call_{at}", "type": "function",
                    "function": {"name": name, "arguments": json.dumps(sent)},
                    "extra_content": {"google": {"thought_signature": f"signed {at}"}},
                }
                for at, (name, sent) in enumerate(calls)
            ]  # fmt: skip
        why = "tool_calls" if calls else "stop"
        return httpx.Response(200, json={
            "choices": [{"index": 0, "finish_reason": why, "message": message}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
        })  # fmt: skip
    if speaks == "responses":
        output: list[dict[str, Any]] = [{"type": "reasoning", "id": "rs_1", "summary": []}]
        if text:
            part = {"type": "output_text", "text": text, "annotations": []}
            output.append({"type": "message", "role": "assistant", "content": [part]})
        output += [
            {"type": "function_call", "id": f"fc_{at}", "call_id": f"call_{at}", "name": name,
             "arguments": json.dumps(sent)}
            for at, (name, sent) in enumerate(calls)
        ]  # fmt: skip
        return httpx.Response(200, json={
            "status": "completed", "incomplete_details": None, "output": output,
            "usage": {"input_tokens": 100, "output_tokens": 20},
        })  # fmt: skip
    blocks: list[dict[str, Any]] = [{"type": "thinking", "thinking": "I should look.",
                                     "signature": "signed"}]  # fmt: skip
    if text:
        blocks.append({"type": "text", "text": text})
    blocks += [
        {"type": "tool_use", "id": f"toolu_{at}", "name": name, "input": sent}
        for at, (name, sent) in enumerate(calls)
    ]
    return httpx.Response(200, json={
        "type": "message", "role": "assistant", "content": blocks,
        "stop_reason": "tool_use" if calls else "end_turn",
        "usage": {"input_tokens": 100, "output_tokens": 20},
    })  # fmt: skip
