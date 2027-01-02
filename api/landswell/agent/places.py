"""The agent's questions to a model in someone's own account, wherever that is.

The Agents SDK thinks in the items of OpenAI's Responses, and `landswell.llm.elsewhere` takes a
conversation in the chat format. Some models also want back what they thought before they called a
tool, signed and unchanged. It travels in an item of its own, which only the place that it came
from gets to see again.
"""

from collections.abc import Sequence
from typing import Any

from agents import ModelResponse, Usage
from agents.models.chatcmpl_converter import Converter
from agents.models.fake_id import FAKE_RESPONSES_ID
from openai.types.responses import (
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseOutputText,
    ResponseReasoningItem,
)
from openai.types.responses.response_usage import InputTokensDetails, OutputTokensDetails

from landswell.llm import elsewhere
from landswell.llm.formats import Message, Question, Said, as_message
from landswell.llm.providers import Model

# What goes along with an answer, in the message that gives it back.
_EXTRAS = ("reasoning_content", "thinking_blocks")


async def ask_place(
    model: Model,
    system: str | None,
    input: Any,
    tools: Sequence[Any],
    *,
    room: int,
    last: bool,
    seconds: float,
) -> ModelResponse:
    """Raises ModelError."""
    assert model.at is not None
    question = Question(
        model.name,
        [{"role": "system", "content": system or ""}, *as_messages(input, model.at.in_log)],
        room,
        temperature=0,
        tools=[dict(Converter.tool_to_openai(tool)) for tool in tools],
        calls=not last,
    )
    said, _ = await elsewhere.ask(model.at, model.manners, question, seconds=seconds)
    return ModelResponse(
        output=as_items(said, model.at.in_log),
        usage=Usage(
            requests=1,
            input_tokens=said.input_tokens,
            output_tokens=said.output_tokens,
            total_tokens=said.input_tokens + said.output_tokens,
            input_tokens_details=InputTokensDetails(
                cached_tokens=said.cached_tokens, cache_write_tokens=0
            ),
            output_tokens_details=OutputTokensDetails(reasoning_tokens=0),
        ),
        response_id=None,
    )


def as_items(said: Said, place: str) -> list[Any]:
    items: list[Any] = []
    if said.thought or said.thinking or any(call.extra for call in said.calls):
        kept = {"place": place, "message": as_message(said)}
        items.append(
            ResponseReasoningItem.model_validate(
                {"id": FAKE_RESPONSES_ID, "type": "reasoning", "summary": [], "provider_data": kept}
            )
        )
    if said.text:
        text = ResponseOutputText(text=said.text, type="output_text", annotations=[])
        items.append(
            ResponseOutputMessage(
                id=FAKE_RESPONSES_ID,
                content=[text],
                role="assistant",
                type="message",
                status="completed",
            )
        )
    items += [
        ResponseFunctionToolCall(
            id=FAKE_RESPONSES_ID,
            call_id=call.id,
            name=call.name,
            arguments=call.arguments,
            type="function_call",
        )
        for call in said.calls
    ]
    return items


def as_messages(input: Any, place: str) -> list[Message]:
    """The conversation so far in the chat format."""
    if not isinstance(input, list):
        return [{"role": "user", "content": input}]
    messages: list[Message] = []
    thought: Message = {}
    for item in input:
        kind = item.get("type", "message")
        if kind == "reasoning":
            kept = item.get("provider_data") or {}
            thought = kept.get("message") or {} if kept.get("place") == place else {}
        elif kind == "function_call_output":
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": item["call_id"],
                    "content": _text(item.get("output")),
                }
            )
        elif kind == "function_call" or item.get("role") == "assistant":
            if not messages or messages[-1]["role"] != "assistant" or "content" in item:
                extras = {name: thought[name] for name in _EXTRAS if name in thought}
                messages.append({"role": "assistant", "content": "", **extras})
            if kind == "function_call":
                _call(messages[-1], item, thought)
            else:
                messages[-1]["content"] = _text(item.get("content"))
        elif kind == "message":
            messages.append({"role": "user", "content": _text(item.get("content"))})
    return messages


def _call(message: Message, item: dict[str, Any], thought: Message) -> None:
    calls = message.setdefault("tool_calls", [])
    before = thought.get("tool_calls") or []
    signed = before[len(calls)].get("extra_content") if len(before) > len(calls) else None
    calls.append(
        {
            "id": item["call_id"],
            "type": "function",
            "function": {"name": item["name"], "arguments": item["arguments"]},
            **({"extra_content": signed} if signed else {}),
        }
    )


def _text(content: Any) -> str:
    if isinstance(content, str) or content is None:
        return content or ""
    return "\n".join(part["text"] for part in content if part.get("text"))
