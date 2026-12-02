"""The Anthropic Messages API (Claude) as a `Conversation` (see conversation.py).

How it differs from the Responses API, and what this file does about it:

| Responses (UNC)                    | Anthropic Messages                                  |
|------------------------------------|-----------------------------------------------------|
| `instructions=`                    | `system=`                                           |
| tool `parameters`                  | tool `input_schema`                                 |
| `function_call` item, JSON string  | `tool_use` block, `input` already a dict            |
| `function_call_output` item        | `tool_result` block inside the NEXT user message    |
| `parallel_tool_calls=False`        | `tool_choice` with `disable_parallel_tool_use`      |
| `status == "incomplete"`           | `stop_reason == "max_tokens"` (or "refusal")        |
| input tokens include cached ones   | input, cache reads and cache writes are separate    |

The assistant's reply goes back into the history whole, thinking blocks included:
the Messages API requires that in a tool loop. That is not OpenAI's encrypted
reasoning replay (which stays Responses-only); nothing extra is requested.
"""

import json
from typing import Any, cast

from anthropic import AsyncAnthropic
from anthropic.types import Message, MessageParam, ToolParam
from openai.types.responses import FunctionToolParam

from agents590.masons_special_agent.conversation import (
    MAX_OUTPUT_TOKENS,
    ModelTurn,
    TokenUsage,
    ToolCall,
)

# Stop reasons that mean "a normal, finished reply".
_COMPLETED_STOP_REASONS = {"end_turn", "tool_use", "stop_sequence"}


def anthropic_tool(tool: FunctionToolParam) -> ToolParam:
    """A Responses-style function tool in the Messages API's shape.

    `strict` is left out: our own code checks every argument anyway (submit_answer,
    the steam tool), and strict schemas have extra rules on some providers.
    """
    return {
        "name": tool["name"],
        "description": tool.get("description") or "",
        "input_schema": cast(dict[str, object], tool["parameters"]),
    }


def usage_from_message(message: Message) -> TokenUsage:
    """Anthropic tokens, recorded the OpenAI way (cached tokens counted inside input)."""
    usage = message.usage
    cache_read = usage.cache_read_input_tokens or 0
    cache_write = usage.cache_creation_input_tokens or 0
    return TokenUsage(
        input_tokens=usage.input_tokens + cache_read + cache_write,
        cached_tokens=cache_read,
        output_tokens=usage.output_tokens,
    )


def turn_from_message(message: Message) -> ModelTurn:
    """Translate one Messages API reply."""
    calls: list[ToolCall] = []
    texts: list[str] = []
    for block in message.content:
        if block.type == "tool_use":
            calls.append(ToolCall(block.id, block.name, json.dumps(block.input)))
        elif block.type == "text":
            texts.append(block.text)
    status = "completed" if message.stop_reason in _COMPLETED_STOP_REASONS else None
    if message.stop_reason == "refusal":
        status = "refusal"
    elif status is None:
        # max_tokens, pause_turn, model_context_window_exceeded: the reply is unfinished.
        status = "incomplete"
    return ModelTurn(
        text="".join(texts),
        tool_calls=tuple(calls),
        status=status,
        usage=usage_from_message(message),
        output_kinds=tuple(block.type for block in message.content),
    )


class AnthropicConversation:
    """Claude through the Messages API."""

    def __init__(
        self,
        client: AsyncAnthropic,
        model: str,
        instructions: str,
        tools: list[FunctionToolParam],
        first_message: str,
    ) -> None:
        self.client = client
        self.model = model
        self.instructions = instructions
        self.tools = [anthropic_tool(tool) for tool in tools]
        self.messages: list[MessageParam] = [{"role": "user", "content": first_message}]
        self.last_reply: Message | None = None

    async def next_turn(self) -> ModelTurn:
        message = await self.client.messages.create(
            model=self.model,
            system=self.instructions,
            messages=self.messages,
            tools=self.tools,
            max_tokens=MAX_OUTPUT_TOKENS,
            # One tool call per reply, like parallel_tool_calls=False on Responses.
            tool_choice={"type": "auto", "disable_parallel_tool_use": True},
        )
        self.last_reply = message
        return turn_from_message(message)

    def _keep_last_reply(self) -> None:
        """Add Claude's last reply to the history, once, if it has any content.

        An assistant message with no content blocks is rejected by the API, so an
        empty reply is simply not kept.
        """
        if self.last_reply is not None and self.last_reply.content:
            self.messages.append({"role": "assistant", "content": self.last_reply.content})
        self.last_reply = None

    def _add_user_block(self, block: dict[str, Any]) -> None:
        """Add a block to the user turn being built, or start a new user turn.

        All tool_result blocks for one assistant turn must be in the SAME user
        message, and two user messages in a row are merged by the API anyway, so
        this always adds to the last user message when there is one.
        """
        last = self.messages[-1]
        if last["role"] != "user":
            self.messages.append({"role": "user", "content": [cast(Any, block)]})
            return
        content = last["content"]
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        blocks = [*cast(list[Any], content), block]
        # A new dict instead of editing the old one in place.
        self.messages[-1] = cast(MessageParam, {"role": "user", "content": blocks})

    def add_tool_result(self, call: ToolCall, output: str) -> None:
        self._keep_last_reply()
        self._add_user_block(
            {"type": "tool_result", "tool_use_id": call.call_id, "content": output}
        )

    def add_user_message(self, text: str) -> None:
        self._keep_last_reply()
        self._add_user_block({"type": "text", "text": text})
