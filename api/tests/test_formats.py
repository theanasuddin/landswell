"""One question in the three formats, their answers, and what a refusal teaches."""

import json
import uuid
from typing import Any

import pytest

from landswell.core.outside import CannotOpen
from landswell.llm.elsewhere import list_models
from landswell.llm.formats import (
    Call,
    Learner,
    Manners,
    NoAnswer,
    Question,
    Speaks,
    as_message,
    body_of,
    read,
)
from landswell.llm.places import Place

SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}
LOOK = {
    "type": "function",
    "function": {
        "name": "look_up", "description": "Look a town up.", "strict": True,
        "parameters": {"type": "object", "properties": {"town": {"type": "string"}}},
    },
}  # fmt: skip
# A run of the agent: it was asked, looked something up, and has the result.
TALK: list[dict[str, Any]] = [
    {"role": "system", "content": "You help."},
    {"role": "user", "content": "Where is Oulu?"},
    {
        "role": "assistant", "content": None,
        "thinking_blocks": [{"type": "thinking", "thinking": "Hm.", "signature": "s"}],
        "tool_calls": [
            {
                "id": "call_1", "type": "function",
                "function": {"name": "look_up", "arguments": '{"town": "Oulu"}'},
            }
        ],
    },
    {"role": "tool", "tool_call_id": "call_1", "content": [{"type": "text", "text": "65° N"}]},
]  # fmt: skip


def asked(**more: Any) -> Question:
    return Question("some-model", [*TALK[:2]], 900, **more)


def test_a_form_in_the_chat_format() -> None:
    body = body_of("chat", asked(schema=SCHEMA, temperature=0.6), Manners())
    assert body["max_completion_tokens"] == 900
    assert body["response_format"]["json_schema"] == {
        "name": "answer", "strict": True, "schema": SCHEMA,
    }  # fmt: skip
    assert (body["reasoning_effort"], body["temperature"]) == ("low", 0.6)
    # Many say that they keep to a schema and don't, so it's in the words as well.
    assert body["messages"][0]["content"].startswith("You help.\n\nAnswer with one JSON object")
    assert TALK[0]["content"] == "You help."


def test_a_form_in_responses() -> None:
    body = body_of("responses", asked(schema=SCHEMA), Manners())
    assert (body["instructions"], body["max_output_tokens"]) == ("You help.", 900)
    assert body["input"] == [{"role": "user", "content": "Where is Oulu?"}]
    assert body["text"]["format"]["schema"] == SCHEMA
    assert body["reasoning"] == {"effort": "low"}
    # Theirs would be kept for a month.
    assert body["store"] is False


def test_a_form_in_messages() -> None:
    body = body_of("messages", asked(schema=SCHEMA, temperature=0.6), Manners(effort="medium"))
    assert (body["system"], body["max_tokens"]) == ("You help.", 900)
    assert body["output_config"] == {
        "effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA},
    }  # fmt: skip
    assert "temperature" not in body


def test_what_a_model_turns_down_stays_out() -> None:
    plain = Manners(
        limit="max_tokens", shape="words", most=500,
        without=("effort", "temperature", "parallel", "strict", "store"),
    )  # fmt: skip
    everything = asked(schema=SCHEMA, temperature=0.6, tools=[LOOK])
    chat = body_of("chat", everything, plain)
    assert set(chat) == {"model", "messages", "max_tokens", "tools", "tool_choice"}
    assert chat["max_tokens"] == 500 and "strict" not in chat["tools"][0]["function"]
    assert set(body_of("responses", everything, plain)) == {
        "model", "instructions", "input", "max_output_tokens", "tools", "tool_choice",
    }  # fmt: skip
    messages = body_of("messages", everything, plain)
    assert set(messages) == {"model", "system", "messages", "max_tokens", "tools", "tool_choice"}
    assert "Answer with one JSON object" in messages["system"]
    assert body_of("chat", everything, Manners(shape="json"))["response_format"] == {
        "type": "json_object"
    }


def test_a_run_of_the_agent_in_all_three() -> None:
    question = Question("some-model", TALK, 900, tools=[LOOK], calls=False)
    chat = body_of("chat", question, Manners())
    assert (chat["tool_choice"], chat["parallel_tool_calls"]) == ("none", False)
    assert chat["messages"][2]["content"] == ""
    assert [chat["messages"][at] for at in (0, 1, 3)] == [TALK[at] for at in (0, 1, 3)]

    responses = body_of("responses", question, Manners())
    assert responses["input"][1:] == [
        {
            "type": "function_call", "call_id": "call_1", "name": "look_up",
            "arguments": '{"town": "Oulu"}',
        },
        {"type": "function_call_output", "call_id": "call_1", "output": "65° N"},
    ]  # fmt: skip
    assert responses["tools"] == [{"type": "function", **LOOK["function"]}]  # type: ignore[dict-item]

    messages = body_of("messages", question, Manners())
    assert [turn["role"] for turn in messages["messages"]] == ["user", "assistant", "user"]
    thought, use = messages["messages"][1]["content"]
    assert thought["signature"] == "s"
    assert use == {"type": "tool_use", "id": "call_1", "name": "look_up", "input": {"town": "Oulu"}}
    assert messages["messages"][2]["content"][0]["tool_use_id"] == "call_1"
    assert messages["tools"][0]["input_schema"] == LOOK["function"]["parameters"]  # type: ignore[index]
    assert messages["tool_choice"] == {"type": "none"}


def test_two_things_from_one_side_are_one_turn() -> None:
    talk = [*TALK, {"role": "user", "content": "And Kemi?"}]
    turns = body_of("messages", Question("m", talk, 900), Manners())["messages"]
    assert [block["type"] for block in turns[-1]["content"]] == ["tool_result", "text"]


CHAT = {
    "choices": [
        {
            "finish_reason": "tool_calls",
            "message": {
                "content": None, "reasoning_content": "Hm.",
                # Ollama sends an object.
                "tool_calls": [{"function": {"name": "look_up", "arguments": {"town": "Oulu"}}}],
            },
        }
    ],
    "usage": {
        "prompt_tokens": 50, "completion_tokens": 7, "prompt_tokens_details": {"cached_tokens": 40},
    },
}  # fmt: skip
RESPONSES = {
    "status": "completed", "incomplete_details": None,
    "output": [
        {"type": "reasoning", "summary": []},
        {
            "type": "function_call", "id": "fc_1", "call_id": "call_0", "name": "look_up",
            "arguments": '{"town": "Oulu"}',
        },
    ],
    "usage": {
        "input_tokens": 50, "output_tokens": 7, "input_tokens_details": {"cached_tokens": 40},
    },
}  # fmt: skip
MESSAGES = {
    "stop_reason": "tool_use",
    "content": [
        {"type": "thinking", "thinking": "Hm.", "signature": "s"},
        {"type": "tool_use", "id": "call_0", "name": "look_up", "input": {"town": "Oulu"}},
    ],
    "usage": {"input_tokens": 10, "cache_read_input_tokens": 40, "output_tokens": 7},
}  # fmt: skip


@pytest.mark.parametrize(
    ("speaks", "payload"),
    [("chat", CHAT), ("responses", RESPONSES), ("messages", MESSAGES)],
)
def test_a_call_in_each_format(speaks: Speaks, payload: dict[str, Any]) -> None:
    said = read(speaks, payload)
    assert said.calls == (Call("call_0", "look_up", '{"town": "Oulu"}'),)
    assert (said.input_tokens, said.cached_tokens, said.output_tokens) == (50, 40, 7)
    assert (said.text, said.stopped) == ("", None)
    assert bool(said.thought) == (speaks == "chat")
    assert bool(said.thinking) == (speaks == "messages")


@pytest.mark.parametrize(
    ("speaks", "payload"),
    [
        ("chat", {"choices": [{"finish_reason": "length", "message": {"content": "I"}}]}),
        (
            "responses",
            {
                "incomplete_details": {"reason": "max_output_tokens"},
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "I"}]}],
            },
        ),
        ("messages", {"stop_reason": "max_tokens", "content": [{"type": "text", "text": "I"}]}),
    ],
)
def test_an_answer_that_was_cut_off(speaks: Speaks, payload: dict[str, Any]) -> None:
    said = read(speaks, payload)
    assert (said.text, said.stopped, said.output_tokens) == ("I", "cut_off", 0)


def test_an_answer_goes_back_as_it_came() -> None:
    signed = {"google": {"thought_signature": "abc"}}
    payload = json.loads(json.dumps(CHAT))
    payload["choices"][0]["message"]["tool_calls"][0]["extra_content"] = signed
    message = as_message(read("chat", payload))
    assert message["reasoning_content"] == "Hm."
    [call] = message["tool_calls"]
    assert (call["id"], call["extra_content"]) == ("call_0", signed)
    talk = [as_message(read("messages", MESSAGES))]
    [turn] = body_of("messages", Question("m", talk, 9), Manners())["messages"]
    assert turn["content"] == MESSAGES["content"]


@pytest.mark.parametrize("speaks", ["chat", "responses", "messages"])
@pytest.mark.parametrize("payload", [{}, {"choices": []}, {"output": [{}]}, {"content": "no"}])
def test_something_else(speaks: Speaks, payload: dict[str, Any]) -> None:
    with pytest.raises(NoAnswer):
        read(speaks, payload)


# What refusals teach. These are what the providers say, with other model names.


@pytest.mark.parametrize(
    ("speaks", "said", "then"),
    [
        (
            "chat",
            "Unrecognized request argument supplied: reasoning_effort",
            Manners(without=("effort",)),
        ),
        (
            "chat",
            "Unsupported value: 'reasoning_effort' does not support 'low' with this model. "
            "Supported values are: 'medium', 'high'.",
            Manners(effort="medium"),
        ),
        (
            "chat",
            "Unsupported value: 'temperature' does not support 0.6 with this model. Only the "
            "default (1) value is supported.",
            Manners(without=("temperature",)),
        ),
        (
            "chat",
            "Extra inputs are not permitted: max_completion_tokens",
            Manners(limit="max_tokens"),
        ),
        (
            "chat",
            "max_tokens is too large: 9000. This model supports at most 4096 completion tokens.",
            Manners(most=4096),
        ),
        ("messages", "max_tokens: 9000 > 8192, which is the maximum", Manners(most=8192)),
        ("chat", "This response_format type is unavailable now", Manners(shape="json")),
        (
            "messages",
            "output_config.format: Extra inputs not permitted",
            Manners(shape="words"),
        ),
        (
            "messages",
            "output_config.effort: Extra inputs are not permitted",
            Manners(without=("effort",)),
        ),
        ("chat", "Unknown parameter: 'parallel_tool_calls'.", Manners(without=("parallel",))),
        ("chat", "Bad request", Manners(without=("effort",))),
        (
            "chat",
            "Function tools with reasoning_effort are not supported in /v1/chat/completions. "
            "Please use /v1/responses instead.",
            Manners(speaks="responses"),
        ),
    ],
)
def test_one_refusal(speaks: Speaks, said: str, then: Manners) -> None:
    learner = Learner(speaks)
    assert learner.learn(said)
    assert learner.manners == then


@pytest.mark.parametrize("speaks", ["chat", "responses", "messages"])
@pytest.mark.parametrize("said", ["No.", "schema", "max_completion_tokens", "4096 tokens at most"])
def test_it_gives_up_in_the_end(speaks: Speaks, said: str) -> None:
    learner = Learner(speaks)
    tries = 0
    while learner.learn(said):
        tries += 1
        assert tries < 12
    assert learner.manners.shape == "words"
    json.dumps(body_of(speaks, asked(schema=SCHEMA, tools=[LOOK]), learner.manners))


@pytest.mark.parametrize("host", ["10.0.0.7", "127.0.0.1", "169.254.169.254", "192.168.1.5"])
async def test_nobody_gets_into_our_network(host: str) -> None:
    for address in (f"https://{host}/v1", f"http://{host}/v1"):
        with pytest.raises(CannotOpen):
            await list_models(Place(uuid.uuid4(), "Inside", address))
