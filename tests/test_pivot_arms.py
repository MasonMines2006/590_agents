"""Tests for the PIVOT arms: the same agent with four different tool setups.

A0 closed book: only submit_answer.
A1 + shell (Python available, but no steam library).
A2 + printed steam tables as text files (same tools as A1).
B  + the typed steam_properties tool and its skill doc (PIPE).

Every model call is faked (see fake_model.py), so these tests cost nothing.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
from fake_model import final_response, tool_response, use_fake_model

from agents590.contracts import RunContext
from agents590.masons_special_agent import agent as agent_module
from agents590.masons_special_agent import pivot
from agents590.masons_special_agent.agent import MasonsSpecialAgent
from agents590.masons_special_agent.arms import pivot_a0, pivot_a1, pivot_a2, pivot_b


def tool_names(agent: MasonsSpecialAgent) -> set[str]:
    return {tool["name"] for tool in agent.tool_definitions()}


def run(agent: MasonsSpecialAgent, context: RunContext) -> str:
    return asyncio.run(agent.run("What is Tsat at 14.696 psia?", context))


SUBMIT_212 = {"value": 212.0, "unit": "degF", "flagged": False}


# --- each arm offers exactly its tools ----------------------------------------------


def test_each_arm_offers_exactly_its_tools() -> None:
    assert tool_names(pivot_a0()) == {"submit_answer"}
    assert tool_names(pivot_a1()) == {"shell", "submit_answer"}
    # A2 differs from A1 only by the table files (and one prompt line), not by tools.
    assert tool_names(pivot_a2()) == {"shell", "submit_answer"}
    assert tool_names(pivot_b()) == {"shell", "submit_answer", "steam_properties", "load_skill"}


def test_arms_never_offer_coding_tools_or_subagents() -> None:
    for make in (pivot_a0, pivot_a1, pivot_a2, pivot_b):
        assert not tool_names(make()) & {"write_file", "read_file", "delegate"}


def test_plain_agent_is_unchanged() -> None:
    assert "submit_answer" not in tool_names(MasonsSpecialAgent())
    assert "delegate" in tool_names(MasonsSpecialAgent())


def test_arms_share_one_prompt_and_differ_only_in_their_help(tmp_path: Path) -> None:
    prompts = {
        name: make().system_prompt(RunContext(cwd=tmp_path))
        for name, make in {"A0": pivot_a0, "A1": pivot_a1, "A2": pivot_a2, "B": pivot_b}.items()
    }
    for prompt in prompts.values():
        assert prompt.startswith(pivot.BASE_PROMPT)
    assert str(pivot.STEAM_TABLES_DIR) in prompts["A2"]
    assert str(pivot.STEAM_TABLES_DIR) not in prompts["A1"]
    assert "steam-properties" in prompts["B"]
    assert "shell" not in prompts["A0"]


def test_arms_default_to_fifteen_turns(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The model never submits, so the run stops at the turn limit.
    replies = [tool_response(arguments={"command": "pwd"}) for _ in range(20)]
    fake = use_fake_model(monkeypatch, replies)

    answer = run(pivot_a1(), RunContext(cwd=tmp_path))

    assert len(fake.requests) == pivot.PIVOT_MAX_TURNS == 15
    assert answer == "Could not finish the task in 15 model calls."


# --- submit_answer ------------------------------------------------------------------


def test_submit_answer_writes_answer_json_and_ends_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = use_fake_model(
        monkeypatch,
        [tool_response("submit_answer", SUBMIT_212), final_response("never needed")],
    )

    answer = run(pivot_a0(), RunContext(cwd=tmp_path))

    assert json.loads((tmp_path / "answer.json").read_text()) == SUBMIT_212
    # The run ends right after a valid submission: no extra (paid) model call.
    assert len(fake.requests) == 1
    assert answer == "Submitted: 212.0 degF (flagged=False)"


@pytest.mark.parametrize(
    "arguments",
    [
        {"value": "212", "unit": "degF", "flagged": False},
        {"value": True, "unit": "degF", "flagged": False},
        {"value": float("inf"), "unit": "degF", "flagged": False},
        {"value": 212.0, "unit": "degF", "flagged": "no"},
        {"value": 212.0, "unit": 5, "flagged": False},
    ],
)
def test_bad_submission_is_refused_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, arguments: dict[str, object]
) -> None:
    use_fake_model(
        monkeypatch,
        [tool_response("submit_answer", arguments), tool_response("submit_answer", SUBMIT_212)],
    )

    run(pivot_a0(), RunContext(cwd=tmp_path))

    # The first (bad) call got an error back; the second, valid one was saved.
    assert json.loads((tmp_path / "answer.json").read_text()) == SUBMIT_212


def test_flagged_answer_needs_no_number(tmp_path: Path) -> None:
    result = pivot.submit_answer({"value": None, "unit": "", "flagged": True}, tmp_path)

    assert result.ok
    assert json.loads((tmp_path / "answer.json").read_text())["flagged"] is True


def test_closed_book_arm_cannot_use_the_shell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = use_fake_model(
        monkeypatch,
        [tool_response("shell", {"command": "ls"}), tool_response("submit_answer", SUBMIT_212)],
    )

    run(pivot_a0(), RunContext(cwd=tmp_path))

    second_input = json.dumps(fake.requests[1]["input"], default=str)
    assert "not available in this arm" in second_input


# --- the leak check: A0-A2 must not reach a steam library --------------------------


@pytest.mark.parametrize(
    "command",
    [
        "python3 -m pip install iapws",
        "pip install CoolProp",
        "uv pip install iapws",
        "python3 -c 'import ensurepip'",
        "python3 -c \"import urllib.request; urllib.request.urlopen('https://pypi.org')\"",
    ],
)
def test_arms_refuse_installing_or_downloading_packages(command: str) -> None:
    assert pivot.pivot_shell_refusal(command) is not None


def test_arms_allow_plain_python_arithmetic() -> None:
    assert pivot.pivot_shell_refusal("python3 -c 'print(1180.2 - 1031.0)'") is None
    assert pivot.pivot_shell_refusal(f"grep 212 {pivot.STEAM_TABLES_DIR}/x.txt") is None
    # Inside Harbor the tables live under /installed-agent/...; A2 must be able to read them.
    tables = "/installed-agent/agents590/source/src/agents590/masons_special_agent/steam_tables"
    assert pivot.pivot_shell_refusal(f"grep 212 {tables}/saturated_by_temperature.txt") is None


def test_shell_environment_drops_the_agents_own_virtualenv() -> None:
    # The agent's venv (where arm B's iapws lives) must not be on the shell's PATH,
    # or `python3` in the shell would be the venv Python and could import iapws.
    venv_bin = str(Path(sys.prefix) / "bin")
    environment = agent_module.shell_environment(isolate_python=True)

    assert venv_bin not in environment["PATH"].split(os.pathsep)
    assert "VIRTUAL_ENV" not in environment
    assert "PYTHONPATH" not in environment
    assert environment["PYTHONNOUSERSITE"] == "1"


def test_leak_check_reports_whether_the_shell_can_import_a_steam_library(tmp_path: Path) -> None:
    # A fake "iapws" next to the shell's working directory is importable, so the
    # check must report it. This is what the A-arm diagnostics record each run.
    (tmp_path / "iapws.py").write_text("")
    found = asyncio.run(pivot.steam_libraries_reachable(tmp_path))

    assert "iapws" in found


def test_leak_check_is_empty_in_a_clean_directory(tmp_path: Path) -> None:
    found = asyncio.run(pivot.steam_libraries_reachable(tmp_path))

    # The system python3 used by the shell has no steam library.
    assert found == []


# --- A2: printed steam tables -------------------------------------------------------


def test_printed_tables_exist_and_hold_standard_rows() -> None:
    names = {path.name for path in pivot.STEAM_TABLES_DIR.glob("*.txt")}
    assert names == {
        "README.txt",
        "saturated_by_temperature.txt",
        "saturated_by_pressure.txt",
        "superheated.txt",
    }
    by_temp = (pivot.STEAM_TABLES_DIR / "saturated_by_temperature.txt").read_text()
    # 212 F row (ITS-90): Psat = 14.71 psia and hg = 1150.3 Btu/lbm.
    row = next(line for line in by_temp.splitlines() if line.split()[:1] == ["212"])
    assert "14.71" in row
    assert "1150.3" in row


# --- diagnostics --------------------------------------------------------------------


def test_diagnostics_record_tool_calls_tokens_and_stop_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "logs" / "trajectory.json"
    monkeypatch.setenv("AGENTS590_ATIF_PATH", str(out))
    work = tmp_path / "app"
    work.mkdir()
    use_fake_model(
        monkeypatch,
        [
            tool_response("shell", {"command": "pwd"}, tokens=(100, 0, 10)),
            tool_response("shell", {"command": "curl x"}, tokens=(200, 50, 20)),
            tool_response("submit_answer", SUBMIT_212, tokens=(300, 100, 30)),
        ],
    )

    run(pivot_a1(), RunContext(cwd=work))

    diagnostics = json.loads((out.parent / "pivot_diagnostics.json").read_text())
    assert diagnostics["arm"] == "A1"
    assert diagnostics["tool_calls"] == {"shell": 2, "submit_answer": 1}
    assert diagnostics["tool_errors"] == {"shell": 1}
    assert diagnostics["model_calls"] == 3
    assert diagnostics["input_tokens"] == 600
    assert diagnostics["cached_tokens"] == 150
    assert diagnostics["output_tokens"] == 60
    assert diagnostics["stop_reason"] == "submitted"
    assert diagnostics["submitted"] == SUBMIT_212
    assert diagnostics["steam_libraries_reachable"] == []
    assert diagnostics["wall_seconds"] >= 0


# --- fixes from the first live trial ----------------------------------------------


def test_python_heredoc_runs_in_an_arm_shell(tmp_path: Path) -> None:
    command = "python3 - <<'EOF'\nx = 630\nprint(x - 420.4)\nEOF"
    action = tool_response(arguments={"command": command}).output[0]

    output = asyncio.run(pivot_a1().handle_tool_call(action, RunContext(cwd=tmp_path)))  # type: ignore[arg-type]

    assert output.startswith("[exit code 0]")
    assert "209.6" in output


@pytest.mark.parametrize(
    "command",
    [
        "python3 - <<'EOF'\nimport urllib.request\nEOF",  # forbidden body
        "python3 - <<EOF\nprint($HOME)\nEOF",  # unquoted tag: the shell would expand $HOME
        "cat - <<'EOF'\nhi\nEOF\nls",  # not python3, and a command after the tag
    ],
)
def test_unsafe_heredocs_are_refused(tmp_path: Path, command: str) -> None:
    action = tool_response(arguments={"command": command}).output[0]

    output = asyncio.run(pivot_a1().handle_tool_call(action, RunContext(cwd=tmp_path)))  # type: ignore[arg-type]

    assert output.startswith("[error]")


def test_empty_reply_gets_one_nudge_then_the_run_continues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "logs" / "trajectory.json"
    monkeypatch.setenv("AGENTS590_ATIF_PATH", str(out))
    fake = use_fake_model(
        monkeypatch, [final_response(""), tool_response("submit_answer", SUBMIT_212)]
    )

    answer = run(pivot_a1(), RunContext(cwd=tmp_path))

    assert answer.startswith("Submitted:")
    assert "submit_answer" in json.dumps(fake.requests[1]["input"], default=str)
    diagnostics = json.loads((out.parent / "pivot_diagnostics.json").read_text())
    assert diagnostics["nudges"] == 1


def test_second_empty_reply_still_stops(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_fake_model(monkeypatch, [final_response(""), final_response(" ")])

    answer = run(pivot_a1(), RunContext(cwd=tmp_path))

    assert answer == "Stopped: the model returned neither a tool call nor an answer."


def test_arms_replay_encrypted_reasoning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = use_fake_model(monkeypatch, [tool_response("submit_answer", SUBMIT_212)])

    run(pivot_a1(), RunContext(cwd=tmp_path))

    assert fake.requests[0]["include"] == ["reasoning.encrypted_content"]
