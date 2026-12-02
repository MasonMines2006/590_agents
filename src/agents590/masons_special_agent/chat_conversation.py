"""OpenAI-compatible Chat Completions as a `Conversation` (see conversation.py).

One translation covers OpenRouter, Groq, Together, Ollama, vLLM and LM Studio, which
all speak `POST /v1/chat/completions`. How it differs from the Responses API:

| Responses (UNC)                    | Chat Completions                                  |
|------------------------------------|---------------------------------------------------|
| `instructions=`                    | a first `{"role": "system"}` message              |
| tool `{"type", "name", ...}`       | `{"type": "function", "function": {...}}`         |
| `function_call` item               | `message.tool_calls[i]` (id, function.name/arguments) |
| `function_call_output` item        | a `{"role": "tool", "tool_call_id": ...}` message |
| `status == "incomplete"`           | `finish_reason == "length"`                       |
| `max_output_tokens`                | `max_tokens`                                      |

Reasoning models on these servers (gpt-oss, Qwen3, DeepSeek-R1) may return their
reasoning as extra text fields (`reasoning`, `reasoning_content`). Those are not sent
back; DeepSeek's API rejects requests that include them. The one exception is
OpenRouter's `reasoning_details`, which OpenRouter asks callers to return in tool
loops (see _keep_last_reply).
"""

from typing import Any, cast

from openai import AsyncOpenAI, omit
from openai.types.chat import (
    ChatCompletion,
    ChatCompletionFunctionToolParam,
    ChatCompletionMessage,
    ChatCompletionMessageFunctionToolCall,
    ChatCompletionMessageParam,
)
from openai.types.responses import FunctionToolParam

from agents590.masons_special_agent.conversation import (
    MAX_OUTPUT_TOKENS,
    ModelTurn,
    TokenUsage,
    ToolCall,
)


def chat_tool(tool: FunctionToolParam) -> ChatCompletionFunctionToolParam:
    """A Responses-style function tool in Chat Completions' shape (no `strict`)."""
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool.get("description") or "",
            "parameters": cast(dict[str, object], tool["parameters"]),
        },
    }


def _status(finish_reason: str | None) -> str:
    if finish_reason == "length":
        return "incomplete"
    if finish_reason == "content_filter":
        return "refusal"
    # "stop", "tool_calls", and None from servers that leave it out.
    return "completed"


def _tool_calls(message: ChatCompletionMessage, turn_number: int) -> list[ToolCall]:
    calls: list[ToolCall] = []
    for index, call in enumerate(message.tool_calls or []):
        if not isinstance(call, ChatCompletionMessageFunctionToolCall):
            continue  # "custom" tools: we never offer any
        # Some local servers send no id; make one so the tool reply still matches.
        call_id = call.id or f"call_{turn_number}_{index}"
        calls.append(ToolCall(call_id, call.function.name, call.function.arguments))
    return calls


def turn_from_completion(completion: ChatCompletion, turn_number: int = 0) -> ModelTurn:
    """Translate one Chat Completions reply (the first choice)."""
    if not completion.choices:
        # Some hosted routes answer an upstream error with an empty choice list.
        return ModelTurn(text="", tool_calls=(), status="failed", usage=None)
    choice = completion.choices[0]
    message = choice.message
    usage = None
    if completion.usage is not None:
        details = completion.usage.prompt_tokens_details
        usage = TokenUsage(
            input_tokens=completion.usage.prompt_tokens,
            cached_tokens=(details.cached_tokens or 0) if details is not None else 0,
            output_tokens=completion.usage.completion_tokens,
        )
    calls = _tool_calls(message, turn_number)
    kinds = (["text"] if message.content else []) + ["tool_call"] * len(calls)
    return ModelTurn(
        text=message.content or "",
        tool_calls=tuple(calls),
        status=_status(cast(str | None, choice.finish_reason)),
        usage=usage,
        output_kinds=tuple(kinds),
    )


class ChatConversation:
    """Any OpenAI-compatible Chat Completions endpoint."""

    def __init__(
        self,
        client: AsyncOpenAI,
        model: str,
        instructions: str,
        tools: list[FunctionToolParam],
        first_message: str,
        *,
        send_parallel_tool_calls: bool = True,
    ) -> None:
        self.client = client
        self.model = model
        self.tools = [chat_tool(tool) for tool in tools]
        self.send_parallel_tool_calls = send_parallel_tool_calls
        self.messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": instructions},
            {"role": "user", "content": first_message},
        ]
        self.turns = 0
        self.last_reply: tuple[ChatCompletionMessage, tuple[ToolCall, ...]] | None = None

    async def next_turn(self) -> ModelTurn:
        completion = await self.client.chat.completions.create(
            model=self.model,
            messages=self.messages,
            tools=self.tools,
            max_tokens=MAX_OUTPUT_TOKENS,
            # One tool call per reply, like the Responses arms. `omit` leaves the field
            # out of the request for servers that reject it (Ollama).
            parallel_tool_calls=False if self.send_parallel_tool_calls else omit,
        )
        turn = turn_from_completion(completion, self.turns)
        self.turns += 1
        if completion.choices:
            self.last_reply = (completion.choices[0].message, turn.tool_calls)
        return turn

    def _keep_last_reply(self) -> None:
        """Add the model's last reply to the history, once, unless it was empty."""
        if self.last_reply is None:
            return
        message, calls = self.last_reply
        self.last_reply = None
        if not message.content and not calls:
            return  # an empty assistant message is rejected by some servers
        entry: dict[str, Any] = {"role": "assistant", "content": message.content}
        if calls:
            # The ids we use (possibly made up), so each tool reply matches its call.
            entry["tool_calls"] = [
                {
                    "id": call.call_id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": call.arguments},
                }
                for call in calls
            ]
        # OpenRouter returns reasoning models' (often encrypted) reasoning as
        # `reasoning_details` and asks for it back, unchanged, in tool loops; Claude and
        # GPT-5 through OpenRouter need it. Only this field is passed through, and only
        # when the server sent it, so other servers' requests are unchanged.
        details = (message.model_extra or {}).get("reasoning_details")
        if details:
            entry["reasoning_details"] = details
        self.messages.append(cast(ChatCompletionMessageParam, entry))

    def add_tool_result(self, call: ToolCall, output: str) -> None:
        self._keep_last_reply()
        self.messages.append({"role": "tool", "tool_call_id": call.call_id, "content": output})

    def add_user_message(self, text: str) -> None:
        self._keep_last_reply()
        self.messages.append({"role": "user", "content": text})
