"""Fake Anthropic and Chat Completions clients, so no test makes a real (paid) call.

Each fake records a deep copy of every request's keyword arguments in `requests`
(the conversation list is changed in place between calls, so a copy is needed to
see what was sent at that moment) and returns the next prepared reply.
"""

import copy
import json

from anthropic.types import Message, TextBlock, ThinkingBlock, ToolUseBlock, Usage
from openai import Omit
from openai.types.chat import ChatCompletion, ChatCompletionMessage
from openai.types.chat.chat_completion import Choice
from openai.types.chat.chat_completion_message_function_tool_call import (
    ChatCompletionMessageFunctionToolCall,
    Function,
)
from openai.types.completion_usage import CompletionUsage, PromptTokensDetails

# --- Anthropic Messages -------------------------------------------------------------


def anthropic_reply(
    *,
    text: str = "",
    tool: tuple[str, dict[str, object]] | None = None,
    stop_reason: str = "end_turn",
    tokens: tuple[int, int, int, int] = (100, 0, 0, 20),
    thinking: bool = False,
) -> Message:
    """A Messages reply. tokens = (input, cache_read, cache_creation, output)."""
    content: list[object] = []
    if thinking:
        content.append(ThinkingBlock(type="thinking", thinking="", signature="sig-1"))
    if text:
        content.append(TextBlock(type="text", text=text))
    if tool is not None:
        name, arguments = tool
        content.append(ToolUseBlock(type="tool_use", id="toolu_1", name=name, input=arguments))
        stop_reason = "tool_use" if stop_reason == "end_turn" else stop_reason
    input_tokens, cache_read, cache_creation, output_tokens = tokens
    usage = Usage(
        input_tokens=input_tokens,
        cache_read_input_tokens=cache_read,
        cache_creation_input_tokens=cache_creation,
        output_tokens=output_tokens,
    )
    return Message.model_construct(
        id="msg_1",
        type="message",
        role="assistant",
        model="claude-test",
        content=content,
        stop_reason=stop_reason,
        usage=usage,
    )


class FakeAnthropicMessages:
    def __init__(self, replies: list[Message | Exception]) -> None:
        self.replies = replies
        self.requests: list[dict[str, object]] = []

    async def create(self, **kwargs: object) -> Message:
        self.requests.append(copy.deepcopy(kwargs))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class FakeAnthropicClient:
    def __init__(self, replies: list[Message | Exception]) -> None:
        self.messages = FakeAnthropicMessages(replies)

    async def __aenter__(self) -> "FakeAnthropicClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None


# --- Chat Completions ---------------------------------------------------------------


def chat_reply(
    *,
    text: str | None = None,
    tool: tuple[str, dict[str, object] | str] | None = None,
    finish_reason: str = "stop",
    tokens: tuple[int, int, int] | None = (100, 0, 20),
    call_id: str = "call_1",
) -> ChatCompletion:
    """A Chat Completions reply. tokens = (prompt, cached, completion) or None."""
    tool_calls = None
    if tool is not None:
        name, arguments = tool
        raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
        tool_calls = [
            ChatCompletionMessageFunctionToolCall(
                id=call_id, type="function", function=Function(name=name, arguments=raw)
            )
        ]
        finish_reason = "tool_calls" if finish_reason == "stop" else finish_reason
    message = ChatCompletionMessage(role="assistant", content=text, tool_calls=tool_calls)
    usage = None
    if tokens is not None:
        prompt, cached, completion = tokens
        usage = CompletionUsage(
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=prompt + completion,
            prompt_tokens_details=PromptTokensDetails(cached_tokens=cached),
        )
    choice = Choice.model_construct(index=0, finish_reason=finish_reason, message=message)
    return ChatCompletion.model_construct(
        id="chatcmpl_1",
        object="chat.completion",
        created=0,
        model="open-model",
        choices=[choice],
        usage=usage,
    )


class FakeChatCompletions:
    def __init__(self, replies: list[ChatCompletion | Exception]) -> None:
        self.replies = replies
        self.requests: list[dict[str, object]] = []

    async def create(self, **kwargs: object) -> ChatCompletion:
        # The real SDK leaves `omit` fields out of the request; so does the fake.
        sent = {key: value for key, value in kwargs.items() if not isinstance(value, Omit)}
        self.requests.append(copy.deepcopy(sent))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class FakeChat:
    def __init__(self, replies: list[ChatCompletion | Exception]) -> None:
        self.completions = FakeChatCompletions(replies)


class FakeChatClient:
    def __init__(self, replies: list[ChatCompletion | Exception]) -> None:
        self.chat = FakeChat(replies)

    async def __aenter__(self) -> "FakeChatClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None
