"""One conversation with a model, whatever the provider: the agent loop's view of it.

The agent loop (agent.py) only needs three things from a provider:

    turn = await conversation.next_turn()     # ask the model, get a ModelTurn
    conversation.add_tool_result(call, text)  # answer one of its tool calls
    conversation.add_user_message(text)       # the one "please submit" reminder

Each provider keeps its own message list in its own format and translates its reply
into the same `ModelTurn`:

    Responses (UNC Azure)    ResponsesConversation   (this file)
    Anthropic Messages       AnthropicConversation   (anthropic_conversation.py)
    Chat Completions         ChatConversation        (chat_conversation.py)

`ResponsesConversation` sends exactly the request the agent sent before this file
existed, including the encrypted-reasoning replay, which only the Responses API has.
"""

from dataclasses import dataclass
from typing import Any, Protocol

from openai import AsyncOpenAI
from openai.types.responses import FunctionToolParam, Response, ResponseFunctionToolCall

# The same per-reply output cap for every provider (the "same budget" rule).
MAX_OUTPUT_TOKENS = 8192

# A turn whose status is one of these is a normal, complete reply. Anything else
# ("incomplete", "failed", "refusal", ...) may hold a half-written tool call.
COMPLETED_STATUSES = (None, "completed")


@dataclass(frozen=True)
class ToolCall:
    """One tool call. `arguments` is JSON text, as every provider's loop expects."""

    call_id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class TokenUsage:
    """Tokens for one reply, counted the OpenAI way: cached tokens are INSIDE input."""

    input_tokens: int
    cached_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class ModelTurn:
    """One model reply in provider-neutral form."""

    text: str
    tool_calls: tuple[ToolCall, ...]
    # None or "completed" = fine. "incomplete" = cut off by the token cap.
    status: str | None
    usage: TokenUsage | None
    # The provider's own item/block types, for the "empty reply" log line.
    output_kinds: tuple[str, ...] = ()


class Conversation(Protocol):
    """What the agent loop needs from any provider."""

    async def next_turn(self) -> ModelTurn: ...

    def add_tool_result(self, call: ToolCall, output: str) -> None: ...

    def add_user_message(self, text: str) -> None: ...


class ToolCallLike(Protocol):
    """Anything with a tool name and JSON arguments (ToolCall or a Responses item)."""

    @property
    def name(self) -> str: ...

    @property
    def arguments(self) -> str: ...


def turn_from_response(response: Response) -> ModelTurn:
    """Translate one Responses API reply."""
    calls = tuple(
        ToolCall(call_id=item.call_id, name=item.name, arguments=item.arguments)
        for item in response.output
        if isinstance(item, ResponseFunctionToolCall)
    )
    usage = None
    if response.usage is not None:
        usage = TokenUsage(
            input_tokens=response.usage.input_tokens,
            cached_tokens=response.usage.input_tokens_details.cached_tokens,
            output_tokens=response.usage.output_tokens,
        )
    return ModelTurn(
        text=response.output_text,
        tool_calls=calls,
        status=response.status,
        usage=usage,
        output_kinds=tuple(getattr(item, "type", "?") for item in response.output),
    )


class ResponsesConversation:
    """The UNC Azure OpenAI Responses API, sent exactly as before (store=False + replay)."""

    def __init__(
        self,
        client: AsyncOpenAI,
        model: str,
        instructions: str,
        tools: list[FunctionToolParam],
        first_message: str,
    ) -> None:
        self.client = client
        self.model = model
        self.instructions = instructions
        self.tools = tools
        # One list, changed in place, like the original loop's `items`.
        self.items: list[Any] = [{"role": "user", "content": first_message}]
        # The last reply's output items. They join `items` only when the conversation
        # continues, which keeps every request identical to the pre-refactor agent.
        self.pending_output: list[Any] = []

    async def next_turn(self) -> ModelTurn:
        response: Response = await self.client.responses.create(
            model=self.model,
            input=self.items,
            store=False,
            tools=self.tools,
            background=False,
            instructions=self.instructions,
            max_output_tokens=MAX_OUTPUT_TOKENS,
            # One tool call per reply keeps each step easy to follow in the trace.
            parallel_tool_calls=False,
            # With store=False the server keeps nothing, so ask for the model's
            # (encrypted) reasoning back and replay it next turn. Without it the
            # model forgets its own reasoning between tool calls. (Yewon's agent
            # does the same.) Only the Responses API has this.
            include=["reasoning.encrypted_content"],
        )
        self.pending_output = list(response.output)
        return turn_from_response(response)

    def _keep_last_reply(self) -> None:
        """Add the model's last reply (reasoning, tool calls) to the history, once."""
        self.items += self.pending_output
        self.pending_output = []

    def add_tool_result(self, call: ToolCall, output: str) -> None:
        # Every function_call needs a function_call_output with the same call_id.
        self._keep_last_reply()
        self.items += [{"type": "function_call_output", "call_id": call.call_id, "output": output}]

    def add_user_message(self, text: str) -> None:
        self._keep_last_reply()
        self.items.append({"role": "user", "content": text})
