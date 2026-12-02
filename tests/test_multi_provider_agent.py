"""The same agent loop and the same four arms on Anthropic and Chat Completions providers.

Every model call is faked (tests/fake_providers.py), so these tests cost nothing.
"""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from fake_model import tool_response, use_fake_model
from fake_providers import FakeAnthropicClient, FakeChatClient, anthropic_reply, chat_reply

from agents590.contracts import RunContext
from agents590.masons_special_agent.agent import MasonsSpecialAgent
from agents590.masons_special_agent.arms import pivot_a0, pivot_b
from agents590.masons_special_agent.redaction import is_secret_name
from agents590.model_providers import AnthropicSettings, ChatCompletionsSettings

SUBMIT_212 = {"value": 212.0, "unit": "degF", "flagged": False}


def use_anthropic(monkeypatch: pytest.MonkeyPatch, replies: list[Any]) -> FakeAnthropicClient:
    client = FakeAnthropicClient(replies)
    settings = AnthropicSettings(api_key="synthetic-anthropic-key", model="claude-test")
    monkeypatch.setattr(AnthropicSettings, "create_async_client", lambda _self: client)
    monkeypatch.setattr(MasonsSpecialAgent, "provider_settings", lambda _self, _ctx: settings)
    return client


def use_chat(monkeypatch: pytest.MonkeyPatch, replies: list[Any]) -> FakeChatClient:
    client = FakeChatClient(replies)
    settings = ChatCompletionsSettings(
        provider="groq",
        api_key="synthetic-groq-key",
        model="open-model",
        base_url="https://api.groq.com/openai/v1",
        send_parallel_tool_calls=True,
    )
    monkeypatch.setattr(ChatCompletionsSettings, "create_async_client", lambda _self: client)
    monkeypatch.setattr(MasonsSpecialAgent, "provider_settings", lambda _self, _ctx: settings)
    return client


def run(agent: MasonsSpecialAgent, tmp_path: Path) -> str:
    return asyncio.run(agent.run("What is Tsat at 14.696 psia?", RunContext(cwd=tmp_path)))


def diagnostics(tmp_path: Path) -> dict[str, Any]:
    return json.loads((tmp_path / "pivot_diagnostics.json").read_text())


@pytest.fixture(autouse=True)
def trajectory_in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENTS590_ATIF_PATH", str(tmp_path / "trajectory.json"))


def test_anthropic_arm_b_loads_skill_then_submits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = use_anthropic(
        monkeypatch,
        [
            anthropic_reply(
                tool=("load_skill", {"name": "steam-properties"}), tokens=(500, 0, 0, 30)
            ),
            anthropic_reply(tool=("submit_answer", SUBMIT_212), tokens=(80, 600, 0, 20)),
        ],
    )
    output = run(pivot_b(), tmp_path)

    assert output.startswith("Submitted: 212.0 degF")
    assert json.loads((tmp_path / "answer.json").read_text())["value"] == 212.0
    # The skill text went back to the model as a tool_result.
    second = client.messages.requests[1]["messages"]
    assert isinstance(second, list) and second[-1]["content"][0]["type"] == "tool_result"
    summary = diagnostics(tmp_path)
    assert summary["stop_reason"] == "submitted"
    assert summary["provider"] == "anthropic"
    assert summary["input_tokens"] == 500 + 680
    assert summary["cached_tokens"] == 600
    assert summary["output_tokens"] == 50
    assert summary["model_calls"] == 2


def test_chat_arm_a0_submits_and_records_tokens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = use_chat(
        monkeypatch, [chat_reply(tool=("submit_answer", SUBMIT_212), tokens=(400, 0, 60))]
    )
    output = run(pivot_a0(), tmp_path)
    assert output.startswith("Submitted: 212.0 degF")
    tools = client.chat.completions.requests[0]["tools"]
    assert isinstance(tools, list) and len(tools) == 1  # A0 is closed book
    summary = diagnostics(tmp_path)
    assert summary["provider"] == "groq"
    assert (summary["input_tokens"], summary["output_tokens"]) == (400, 60)
    trajectory = json.loads((tmp_path / "trajectory.json").read_text())
    assert trajectory["final_metrics"]["total_prompt_tokens"] == 400


def test_chat_empty_reply_gets_one_nudge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_chat(
        monkeypatch,
        [chat_reply(text=None), chat_reply(tool=("submit_answer", SUBMIT_212))],
    )
    assert run(pivot_a0(), tmp_path).startswith("Submitted")
    assert diagnostics(tmp_path)["nudges"] == 1


def test_chat_two_empty_replies_stop_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_chat(monkeypatch, [chat_reply(text=None), chat_reply(text="  ")])
    output = run(pivot_a0(), tmp_path)
    assert output == "Stopped: the model returned neither a tool call nor an answer."
    assert diagnostics(tmp_path)["stop_reason"] == "empty_reply"


def test_text_answer_without_submit_is_no_submission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_anthropic(monkeypatch, [anthropic_reply(text="It is 212 degF.")])
    assert run(pivot_a0(), tmp_path) == "It is 212 degF."
    assert diagnostics(tmp_path)["stop_reason"] == "no_submission"


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal"])
def test_anthropic_cut_off_reply_does_not_run_its_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stop_reason: str
) -> None:
    use_anthropic(
        monkeypatch, [anthropic_reply(tool=("submit_answer", SUBMIT_212), stop_reason=stop_reason)]
    )
    output = run(pivot_a0(), tmp_path)
    assert output.startswith("Stopped: the model reply did not complete")
    assert not (tmp_path / "answer.json").exists()
    assert diagnostics(tmp_path)["stop_reason"] == "incomplete_reply"


def test_chat_malformed_arguments_are_a_tool_error_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = use_chat(
        monkeypatch,
        [
            chat_reply(tool=("submit_answer", "{not json")),
            chat_reply(tool=("submit_answer", SUBMIT_212), call_id="call_2"),
        ],
    )
    assert run(pivot_a0(), tmp_path).startswith("Submitted")
    messages = client.chat.completions.requests[1]["messages"]
    assert isinstance(messages, list)
    assert messages[-1]["content"] == "[error] Tool arguments were not valid JSON."


def test_tool_output_is_redacted_for_new_provider_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-groq-secret-123")
    (tmp_path / "notes.txt").write_text("key=synthetic-groq-secret-123\n")
    client = use_chat(
        monkeypatch,
        [
            chat_reply(tool=("shell", {"command": "cat notes.txt"})),
            chat_reply(tool=("submit_answer", SUBMIT_212), call_id="call_2"),
        ],
    )
    run(pivot_b(), tmp_path)
    sent = json.dumps(client.chat.completions.requests[1]["messages"])
    assert "synthetic-groq-secret-123" not in sent
    assert "[REDACTED]" in sent


def test_any_api_key_variable_is_treated_as_secret() -> None:
    assert is_secret_name("ANTHROPIC_API_KEY")
    assert is_secret_name("SOME_TOOL_API_KEY")
    assert is_secret_name("ANTHROPIC_AUTH_TOKEN")
    assert not is_secret_name("OLLAMA_BASE_URL")


# --- the UNC Responses path is unchanged ----------------------------------------------


def test_unc_responses_history_is_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The refactor must send the same Responses requests as before: the reply's output
    # items, then a function_call_output, with store=False and reasoning replay.
    fake = use_fake_model(
        monkeypatch,
        [
            tool_response("load_skill", {"name": "steam-properties"}),
            tool_response("submit_answer", SUBMIT_212),
        ],
    )
    run(pivot_b(), tmp_path)
    second = fake.requests[1]
    assert second["store"] is False and second["background"] is False
    assert second["parallel_tool_calls"] is False
    assert second["include"] == ["reasoning.encrypted_content"]
    assert second["max_output_tokens"] == 8192
    items = second["input"]
    assert isinstance(items, list)
    assert items[0] == {"role": "user", "content": "What is Tsat at 14.696 psia?"}
    assert getattr(items[1], "type", None) == "function_call"
    assert items[2]["type"] == "function_call_output"
    assert items[2]["call_id"] == "call_1"
    # UNC diagnostics do not gain a provider field.
    assert "provider" not in diagnostics(tmp_path)
