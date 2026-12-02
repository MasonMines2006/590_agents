"""Tests for the Dec 2 follow-up arms (exploratory, see pivot/OVERNIGHT_PLAN.md).

A1v2 / Bv2: A1 and B plus two fixes: a reminder when the model answers in text without
calling submit_answer, and a patient API client (longer timeout, 2 retries).
Bp (B-prime): A1 plus the pyXSteam library in the shell, with no typed tool.

The original four arms must behave exactly as before (frozen primary results).
Every model call is faked, so these tests cost nothing.
"""

import asyncio
import json
from pathlib import Path

import pytest
from fake_model import final_response, tool_response, use_fake_model

from agents590.contracts import RunContext
from agents590.masons_special_agent import pivot
from agents590.masons_special_agent.agent import MasonsSpecialAgent
from agents590.masons_special_agent.arms import (
    pivot_a0,
    pivot_a1,
    pivot_a1v2,
    pivot_a2,
    pivot_b,
    pivot_bp,
    pivot_bv2,
)

SUBMIT_212 = {"value": 212.0, "unit": "degF", "flagged": False}


def tool_names(agent: MasonsSpecialAgent) -> set[str]:
    return {tool["name"] for tool in agent.tool_definitions()}


def run(agent: MasonsSpecialAgent, context: RunContext) -> str:
    return asyncio.run(agent.run("What is Tsat at 14.696 psia?", context))


# --- tools and prompts --------------------------------------------------------------


def test_v2_arms_offer_the_same_tools_as_their_originals() -> None:
    assert tool_names(pivot_a1v2()) == tool_names(pivot_a1())
    assert tool_names(pivot_bv2()) == tool_names(pivot_b())


def test_b_prime_offers_only_the_shell_and_submit() -> None:
    assert tool_names(pivot_bp()) == {"shell", "submit_answer"}


def test_v2_prompts_equal_the_originals() -> None:
    # The fixes are in the loop and the client, never in the prompt.
    assert pivot.ARMS["A1v2"].help_text() == pivot.ARMS["A1"].help_text()
    assert pivot.ARMS["Bv2"].help_text() == pivot.ARMS["B"].help_text()


def test_b_prime_prompt_is_a1_plus_one_library_paragraph() -> None:
    a1, bp = pivot.ARMS["A1"].help_text(), pivot.ARMS["Bp"].help_text()
    assert bp.startswith(a1)
    assert "pyXSteam" in bp[len(a1) :]
    assert "UNIT_SYSTEM_FLS" in bp


def test_original_arms_keep_the_old_settings() -> None:
    for name in ("A0", "A1", "A2", "B"):
        arm = pivot.ARMS[name]
        assert not arm.submit_nudge and not arm.patient_api and not arm.steam_library


# --- the submit reminder ------------------------------------------------------------


def test_v2_text_answer_without_submit_gets_one_reminder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "logs" / "trajectory.json"
    monkeypatch.setenv("AGENTS590_ATIF_PATH", str(out))
    fake = use_fake_model(
        monkeypatch,
        [final_response("The answer is 212 degF."), tool_response("submit_answer", SUBMIT_212)],
    )

    answer = run(pivot_bv2(), RunContext(cwd=tmp_path))

    assert answer.startswith("Submitted:")
    assert "submit_answer" in json.dumps(fake.requests[1]["input"], default=str)
    diagnostics = json.loads((out.parent / "pivot_diagnostics.json").read_text())
    assert diagnostics["submit_nudges"] == 1


def test_v2_second_text_answer_still_ends_as_no_submission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "logs" / "trajectory.json"
    monkeypatch.setenv("AGENTS590_ATIF_PATH", str(out))
    use_fake_model(monkeypatch, [final_response("212 degF"), final_response("Still 212 degF")])

    answer = run(pivot_a1v2(), RunContext(cwd=tmp_path))

    assert answer == "Still 212 degF"
    diagnostics = json.loads((out.parent / "pivot_diagnostics.json").read_text())
    assert diagnostics["stop_reason"] == "no_submission"


def test_original_arm_text_answer_gets_no_reminder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = use_fake_model(monkeypatch, [final_response("The answer is 212 degF.")])

    answer = run(pivot_b(), RunContext(cwd=tmp_path))

    assert answer == "The answer is 212 degF."
    assert len(fake.requests) == 1


# --- the patient API client -----------------------------------------------------------


def test_v2_arms_ask_for_a_patient_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = use_fake_model(monkeypatch, [tool_response("submit_answer", SUBMIT_212)])

    run(pivot_bv2(), RunContext(cwd=tmp_path))

    assert fake.client_options == {"timeout": 120.0, "max_retries": 2}


def test_original_arms_keep_the_30_second_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for make in (pivot_a0, pivot_a1, pivot_a2, pivot_b, pivot_bp):
        fake = use_fake_model(monkeypatch, [tool_response("submit_answer", SUBMIT_212)])
        run(make(), RunContext(cwd=tmp_path))
        assert fake.client_options == {}


def test_provider_client_defaults_are_unchanged() -> None:
    from agents590.provider import UNCOpenAISettings

    settings = UNCOpenAISettings(api_key="k" * 20, model="m")
    default = settings.create_async_client()
    patient = settings.create_async_client(timeout=120.0, max_retries=2)
    assert (default.timeout, default.max_retries) == (30.0, 0)
    assert (patient.timeout, patient.max_retries) == (120.0, 2)
