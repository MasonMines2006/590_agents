"""The translation layers: one neutral ModelTurn from Anthropic and Chat Completions replies.

Each test drives a conversation object directly with a fake client (tests/fake_providers.py),
then checks two things: the request the provider would receive, and the neutral turn the
agent loop reads (tool calls, text, status, tokens).
"""

import asyncio
from typing import Any, cast

from fake_providers import (
    FakeAnthropicClient,
    FakeChatClient,
    anthropic_reply,
    chat_reply,
)
from openai.types.responses import FunctionToolParam

from agents590.masons_special_agent.anthropic_conversation import AnthropicConversation
from agents590.masons_special_agent.chat_conversation import ChatConversation
from agents590.masons_special_agent.conversation import ModelTurn, TokenUsage, ToolCall
from agents590.masons_special_agent.pivot import SUBMIT_ANSWER_TOOL

TOOLS: list[FunctionToolParam] = [SUBMIT_ANSWER_TOOL]
ANSWER = {"value": 212.0, "unit": "degF", "flagged": False}


def anthropic(replies: list[Any]) -> tuple[AnthropicConversation, FakeAnthropicClient]:
    client = FakeAnthropicClient(replies)
    conversation = AnthropicConversation(
        cast(Any, client), "claude-test", "SYSTEM", TOOLS, "What is Tsat at 14.7 psia?"
    )
    return conversation, client


def chat(replies: list[Any], parallel_flag: bool = True) -> tuple[ChatConversation, FakeChatClient]:
    client = FakeChatClient(replies)
    conversation = ChatConversation(
        cast(Any, client),
        "open-model",
        "SYSTEM",
        TOOLS,
        "What is Tsat at 14.7 psia?",
        send_parallel_tool_calls=parallel_flag,
    )
    return conversation, client


def turn(conversation: AnthropicConversation | ChatConversation) -> ModelTurn:
    return asyncio.run(conversation.next_turn())


# --- Anthropic Messages ---------------------------------------------------------------


def test_anthropic_request_shape() -> None:
    conversation, client = anthropic([anthropic_reply(text="hi")])
    turn(conversation)
    request = client.messages.requests[0]
    assert request["model"] == "claude-test"
    assert request["system"] == "SYSTEM"
    assert request["max_tokens"] == 8192
    assert request["messages"] == [{"role": "user", "content": "What is Tsat at 14.7 psia?"}]
    # One tool call per reply, like parallel_tool_calls=False on the Responses API.
    assert request["tool_choice"] == {"type": "auto", "disable_parallel_tool_use": True}
    tools = cast(list[dict[str, object]], request["tools"])
    assert tools == [
        {
            "name": "submit_answer",
            "description": SUBMIT_ANSWER_TOOL["description"],
            "input_schema": SUBMIT_ANSWER_TOOL["parameters"],
        }
    ]
    # No OpenAI-only fields leak into the Anthropic request.
    assert "include" not in request and "store" not in request


def test_anthropic_tool_call_becomes_neutral_tool_call() -> None:
    conversation, _ = anthropic([anthropic_reply(tool=("submit_answer", ANSWER))])
    result = turn(conversation)
    assert result.tool_calls == (
        ToolCall(
            call_id="toolu_1",
            name="submit_answer",
            arguments=('{"value": 212.0, "unit": "degF", "flagged": false}'),
        ),
    )
    assert result.status == "completed"


def test_anthropic_tokens_count_cache_reads_inside_input() -> None:
    # Anthropic's input_tokens excludes cache reads and writes; OpenAI's includes them.
    # Recording the OpenAI way keeps cost comparisons across providers like for like.
    conversation, _ = anthropic([anthropic_reply(text="x", tokens=(50, 300, 25, 40))])
    assert turn(conversation).usage == TokenUsage(
        input_tokens=375, cached_tokens=300, output_tokens=40
    )


def test_anthropic_tool_results_follow_the_assistant_turn() -> None:
    conversation, client = anthropic(
        [anthropic_reply(tool=("submit_answer", ANSWER), thinking=True), anthropic_reply(text="ok")]
    )
    first = turn(conversation)
    conversation.add_tool_result(first.tool_calls[0], "Submitted: 212.0 degF")
    turn(conversation)
    messages = cast(list[dict[str, Any]], client.messages.requests[1]["messages"])
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    # The assistant turn is sent back whole, thinking block included (the API requires it
    # unchanged in a tool loop); this is not OpenAI-style reasoning replay.
    kinds = [getattr(block, "type", None) for block in messages[1]["content"]]
    assert kinds == ["thinking", "tool_use"]
    assert messages[2]["content"] == [
        {"type": "tool_result", "tool_use_id": "toolu_1", "content": "Submitted: 212.0 degF"}
    ]


def test_anthropic_empty_reply_then_nudge_keeps_roles_valid() -> None:
    conversation, client = anthropic([anthropic_reply(), anthropic_reply(text="done")])
    empty = turn(conversation)
    assert empty.text == "" and empty.tool_calls == ()
    conversation.add_user_message("Please submit.")
    turn(conversation)
    messages = cast(list[dict[str, Any]], client.messages.requests[1]["messages"])
    # An empty assistant message is invalid, so it is skipped and the nudge joins
    # the first user turn instead of making two user messages in a row.
    assert [m["role"] for m in messages] == ["user"]
    assert messages[0]["content"] == [
        {"type": "text", "text": "What is Tsat at 14.7 psia?"},
        {"type": "text", "text": "Please submit."},
    ]


def test_anthropic_max_tokens_is_an_incomplete_reply() -> None:
    conversation, _ = anthropic([anthropic_reply(text="cut", stop_reason="max_tokens")])
    assert turn(conversation).status == "incomplete"


def test_anthropic_refusal_is_not_a_completed_reply() -> None:
    conversation, _ = anthropic([anthropic_reply(stop_reason="refusal")])
    assert turn(conversation).status == "refusal"


def test_anthropic_text_is_joined_and_kinds_are_listed() -> None:
    conversation, _ = anthropic([anthropic_reply(text="The answer is 212.", thinking=True)])
    result = turn(conversation)
    assert result.text == "The answer is 212."
    assert result.output_kinds == ("thinking", "text")


# --- Chat Completions -----------------------------------------------------------------


def test_chat_request_shape() -> None:
    conversation, client = chat([chat_reply(text="hi")])
    turn(conversation)
    request = client.chat.completions.requests[0]
    assert request["model"] == "open-model"
    assert request["max_tokens"] == 8192
    assert request["parallel_tool_calls"] is False
    assert request["messages"] == [
        {"role": "system", "content": "SYSTEM"},
        {"role": "user", "content": "What is Tsat at 14.7 psia?"},
    ]
    assert request["tools"] == [
        {
            "type": "function",
            "function": {
                "name": "submit_answer",
                "description": SUBMIT_ANSWER_TOOL["description"],
                "parameters": SUBMIT_ANSWER_TOOL["parameters"],
            },
        }
    ]


def test_chat_can_leave_out_parallel_tool_calls() -> None:
    conversation, client = chat([chat_reply(text="hi")], parallel_flag=False)
    turn(conversation)
    assert "parallel_tool_calls" not in client.chat.completions.requests[0]


def test_chat_tool_call_round_trip() -> None:
    conversation, client = chat(
        [chat_reply(tool=("submit_answer", ANSWER), text=None), chat_reply(text="ok")]
    )
    first = turn(conversation)
    assert first.tool_calls[0].name == "submit_answer"
    assert first.tool_calls[0].call_id == "call_1"
    conversation.add_tool_result(first.tool_calls[0], "Submitted: 212.0 degF")
    turn(conversation)
    messages = cast(list[dict[str, Any]], client.chat.completions.requests[1]["messages"])
    assert messages[2] == {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "call_1",
                "type": "function",
                "function": {"name": "submit_answer", "arguments": first.tool_calls[0].arguments},
            }
        ],
    }
    assert messages[3] == {
        "role": "tool",
        "tool_call_id": "call_1",
        "content": "Submitted: 212.0 degF",
    }


def test_chat_missing_call_id_gets_a_stable_one() -> None:
    # Some local servers send tool calls without an id; the reply must still match.
    conversation, _ = chat([chat_reply(tool=("submit_answer", ANSWER), call_id="")])
    assert turn(conversation).tool_calls[0].call_id == "call_0_0"


def test_chat_tokens_and_missing_usage() -> None:
    conversation, _ = chat(
        [chat_reply(text="a", tokens=(900, 512, 70)), chat_reply(text="b", tokens=None)]
    )
    assert turn(conversation).usage == TokenUsage(
        input_tokens=900, cached_tokens=512, output_tokens=70
    )
    assert turn(conversation).usage is None


def test_chat_length_finish_is_incomplete_and_filter_is_refusal() -> None:
    conversation, _ = chat(
        [chat_reply(text="cut", finish_reason="length"), chat_reply(finish_reason="content_filter")]
    )
    assert turn(conversation).status == "incomplete"
    assert turn(conversation).status == "refusal"


def test_openrouter_reasoning_details_go_back_unchanged() -> None:
    reply = chat_reply(tool=("submit_answer", ANSWER))
    details = [{"type": "reasoning.encrypted", "data": "opaque", "index": 0}]
    reply.choices[0].message = reply.choices[0].message.model_copy(
        update={"reasoning_details": details}
    )
    conversation, client = chat([reply, chat_reply(text="ok")])
    first = turn(conversation)
    conversation.add_tool_result(first.tool_calls[0], "done")
    turn(conversation)
    messages = cast(list[dict[str, Any]], client.chat.completions.requests[1]["messages"])
    assert messages[2]["reasoning_details"] == details


def test_chat_reply_without_choices_is_a_failed_turn() -> None:
    reply = chat_reply(text="x")
    reply.choices = []
    conversation, _ = chat([reply])
    assert turn(conversation).status == "failed"


def test_chat_empty_reply_is_not_sent_back() -> None:
    conversation, client = chat([chat_reply(text=None), chat_reply(text="done")])
    turn(conversation)
    conversation.add_user_message("Please submit.")
    turn(conversation)
    messages = cast(list[dict[str, Any]], client.chat.completions.requests[1]["messages"])
    assert [m["role"] for m in messages] == ["system", "user", "user"]
