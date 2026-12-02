"""Tests for the Dec 2 "close the gap" arms (exploratory, see pivot/CLOSE_THE_GAP_PLAN.md).

B3p = Bv2 + precision rules in the prompt; B3t = B3p + the convert_pressure helper;
B3v = B3t + one check before the answer is final. Every earlier arm must be unchanged,
byte for byte (prompt and tool list), because its results are already reported.
Every model call is faked, so these tests cost nothing.
"""

import asyncio
import hashlib
import json
from pathlib import Path

import pytest
from fake_model import final_response, tool_response, use_fake_model

from agents590.contracts import RunContext
from agents590.masons_special_agent import pivot
from agents590.masons_special_agent.agent import VERIFY_REQUEST, MasonsSpecialAgent
from agents590.masons_special_agent.arms import pivot_b, pivot_b3p, pivot_b3t, pivot_b3v, pivot_bv2
from agents590.masons_special_agent.pressure_tool import (
    PSI_PER_INHG,
    STANDARD_ATMOSPHERE_PSIA,
    convert_pressure,
    run_convert_pressure,
)

SUBMIT_212 = {"value": 212.0, "unit": "degF", "flagged": False}
SUBMIT_213 = {"value": 213.0, "unit": "degF", "flagged": False}

# SHA-256 of each earlier arm's system prompt + tool list, taken on Dec 2 BEFORE the new
# arms were added (the printed-tables path is replaced by "<tables>", since it depends on
# where the repo is checked out).
FROZEN_ARM_FINGERPRINTS = {
    "A0": "0c4fd6c1d7cb229b2c0adc8207817fc7472560856a5077ca1098349d7b68c13d",
    "A1": "90e0a834d0e07e5889c363c3730f3e2e12872392a7e321385835ef48baf3c6b9",
    "A2": "b96515be2c18608b5da8170f70bf7d7c79d78ffbde9b079b0346ddc1128ca47f",
    "B": "84fb612f0c62a4f043d1c6e243cf9d4edd300be01198f44b0ca6b3bb25c55b61",
    "A1v2": "90e0a834d0e07e5889c363c3730f3e2e12872392a7e321385835ef48baf3c6b9",
    "Bv2": "84fb612f0c62a4f043d1c6e243cf9d4edd300be01198f44b0ca6b3bb25c55b61",
    "Bp": "175ab2970e9552788bef727600829d3b632de35b8ae2aeaba386932561f875a0",
}


def fingerprint(arm: pivot.Arm) -> str:
    agent = MasonsSpecialAgent(arm=arm)
    prompt = (pivot.BASE_PROMPT + arm.help_text()).replace(str(pivot.STEAM_TABLES_DIR), "<tables>")
    blob = json.dumps({"prompt": prompt, "tools": agent.tool_definitions()}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def tool_names(agent: MasonsSpecialAgent) -> list[str]:
    return [tool["name"] for tool in agent.tool_definitions()]


def run(agent: MasonsSpecialAgent, context: RunContext) -> str:
    return asyncio.run(agent.run("What is Tsat at 14.696 psia?", context))


def diagnostics(out: Path) -> dict[str, object]:
    return json.loads((out.parent / "pivot_diagnostics.json").read_text())


# --- earlier arms are untouched ---------------------------------------------------------


@pytest.mark.parametrize("name", sorted(FROZEN_ARM_FINGERPRINTS))
def test_earlier_arms_keep_their_exact_prompt_and_tools(name: str) -> None:
    assert fingerprint(pivot.ARMS[name]) == FROZEN_ARM_FINGERPRINTS[name]


def test_earlier_arms_have_none_of_the_new_settings() -> None:
    for name in FROZEN_ARM_FINGERPRINTS:
        arm = pivot.ARMS[name]
        assert not (arm.precision_rules or arm.pressure_tool or arm.verify_submit)


# --- the ladder: each new arm adds one thing ----------------------------------------------


def test_b3p_is_bv2_plus_the_precision_paragraph() -> None:
    bv2, b3p = pivot.ARMS["Bv2"].help_text(), pivot.ARMS["B3p"].help_text()
    assert b3p == bv2 + pivot.PRECISION_HELP
    assert tool_names(pivot_b3p()) == tool_names(pivot_bv2())


def test_b3t_adds_the_pressure_tool_and_its_paragraph() -> None:
    b3t = pivot.ARMS["B3t"].help_text()
    assert pivot.PRESSURE_TOOL_HELP in b3t
    assert b3t.replace(pivot.PRESSURE_TOOL_HELP, "") == pivot.ARMS["B3p"].help_text()
    names = tool_names(pivot_b3t())
    assert names == ["shell", "steam_properties", "load_skill", "convert_pressure", "submit_answer"]


def test_b3v_has_the_same_prompt_and_tools_as_b3t() -> None:
    assert pivot.ARMS["B3v"].help_text() == pivot.ARMS["B3t"].help_text()
    assert tool_names(pivot_b3v()) == tool_names(pivot_b3t())


def test_new_arms_keep_the_v2_fixes() -> None:
    for name in ("B3p", "B3t", "B3v"):
        arm = pivot.ARMS[name]
        assert arm.steam_tool and arm.submit_nudge and arm.patient_api
        assert not arm.steam_tables and not arm.steam_library


# --- convert_pressure ---------------------------------------------------------------------


def converted(value: float, from_unit: str, to_unit: str, atmosphere: float | None) -> float:
    args: dict[str, object] = {
        "value": value,
        "from_unit": from_unit,
        "to_unit": to_unit,
        "atmosphere_psia": atmosphere,
    }
    return float(convert_pressure(args)["value"])  # type: ignore[arg-type]


def test_inch_hg_factor_matches_the_benchmark() -> None:
    assert PSI_PER_INHG == pytest.approx(0.49115414747033753, rel=1e-12)  # pint, via the benchmark
    assert STANDARD_ATMOSPHERE_PSIA == pytest.approx(14.695948775513447, rel=1e-12)


@pytest.mark.parametrize(
    ("value", "from_unit", "to_unit", "atmosphere", "expected"),
    [
        (11, "psig", "psia", None, 25.695949),  # P1773 variant key 25.6959
        (21.0, "inHg_vac", "psia", 15.0, 4.685763),  # P273 variant key 4.685763
        (18.0, "inHg_vac", "psia", 15.0, 6.159226),  # P273 held-out variant key 6.159225
        (28.0, "inHg_vac", "psia", None, 0.9436326),  # B1484 condenser: 28 inches Hg vacuum
        (1.92, "inHg_abs", "psia", None, 0.943016),  # 1.92 inches Hg absolute is NOT 1.92 psia
        (25.695949, "psia", "psig", None, 11.0),
        (0.9436326, "psia", "inHg_vac", None, 28.0),
        (2.0, "inHg_abs", "inHg_vac", None, 27.92126),
    ],
)
def test_convert_pressure_values(
    value: float, from_unit: str, to_unit: str, atmosphere: float | None, expected: float
) -> None:
    assert converted(value, from_unit, to_unit, atmosphere) == pytest.approx(expected, rel=1e-6)


def test_convert_pressure_reports_what_it_used() -> None:
    args: dict[str, object] = {
        "value": 21.0,
        "from_unit": "inHg_vac",
        "to_unit": "psia",
        "atmosphere_psia": 15.0,
    }
    result = json.loads(run_convert_pressure(args))
    assert result["atmosphere_psia"] == 15.0
    assert result["psi_per_inHg"] == pytest.approx(0.4911541)
    assert result["unit"] == "psia"


@pytest.mark.parametrize(
    "args",
    [
        {"value": 40.0, "from_unit": "inHg_vac", "to_unit": "psia", "atmosphere_psia": None},
        {"value": -20.0, "from_unit": "psig", "to_unit": "psia", "atmosphere_psia": None},
        {"value": 10.0, "from_unit": "psig", "to_unit": "psia", "atmosphere_psia": 150.0},
        {"value": True, "from_unit": "psia", "to_unit": "psig", "atmosphere_psia": None},
        {"value": 10.0, "from_unit": "bar", "to_unit": "psia", "atmosphere_psia": None},
        {"value": 10.0, "from_unit": "psia", "to_unit": "psig", "atmosphere_psia": "14.7"},
    ],
)
def test_convert_pressure_errors_come_back_as_json(args: dict[str, object]) -> None:
    result = json.loads(run_convert_pressure(args))
    assert result["error_type"] == "invalid_input"
    assert result["error"]


def test_b3t_can_call_convert_pressure_but_bv2_cannot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = {"value": 11, "from_unit": "psig", "to_unit": "psia", "atmosphere_psia": None}
    for make, allowed in ((pivot_b3t, True), (pivot_bv2, False)):
        fake = use_fake_model(
            monkeypatch,
            [tool_response("convert_pressure", call), tool_response("submit_answer", SUBMIT_212)],
        )
        run(make(), RunContext(cwd=tmp_path))
        reply = json.dumps(fake.requests[1]["input"], default=str)
        assert ("25.69595" in reply) is allowed
        assert ("not available in this arm" in reply) is not allowed


# --- the check before the answer is final (B3v) -----------------------------------------


def test_b3v_first_submission_is_provisional_and_the_second_is_final(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "logs" / "trajectory.json"
    monkeypatch.setenv("AGENTS590_ATIF_PATH", str(out))
    fake = use_fake_model(
        monkeypatch,
        [tool_response("submit_answer", SUBMIT_212), tool_response("submit_answer", SUBMIT_213)],
    )

    answer = run(pivot_b3v(), RunContext(cwd=tmp_path))

    assert answer.startswith("Submitted: 213.0")
    assert len(fake.requests) == 2
    # The model saw the check request after its first submission.
    expected = VERIFY_REQUEST.format(answer="212.0 degF (flagged=False)")
    assert expected in json.dumps(fake.requests[1]["input"], default=str)
    assert json.loads((tmp_path / "answer.json").read_text()) == SUBMIT_213
    summary = diagnostics(out)
    assert summary["stop_reason"] == "submitted"
    assert summary["verify_first"] == SUBMIT_212
    assert summary["submitted"] == SUBMIT_213


def test_b3v_provisional_answer_stands_if_the_model_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "logs" / "trajectory.json"
    monkeypatch.setenv("AGENTS590_ATIF_PATH", str(out))
    use_fake_model(
        monkeypatch,
        [tool_response("submit_answer", SUBMIT_212), final_response("It checks out.")],
    )

    answer = run(pivot_b3v(), RunContext(cwd=tmp_path))

    assert answer == "It checks out."
    assert json.loads((tmp_path / "answer.json").read_text()) == SUBMIT_212
    summary = diagnostics(out)
    assert summary["stop_reason"] == "submitted"
    assert "submit_nudges" not in summary  # the text reply was not treated as a missing answer


def test_b3v_out_of_turns_after_a_provisional_answer_counts_as_submitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "logs" / "trajectory.json"
    monkeypatch.setenv("AGENTS590_ATIF_PATH", str(out))
    use_fake_model(monkeypatch, [tool_response("submit_answer", SUBMIT_212), tool_response()])

    run(pivot_b3v(), RunContext(cwd=tmp_path, max_turns=2))

    assert json.loads((tmp_path / "answer.json").read_text()) == SUBMIT_212
    assert diagnostics(out)["stop_reason"] == "submitted"


def test_a_refused_submission_is_not_provisional(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad = {"value": None, "unit": "degF", "flagged": False}
    fake = use_fake_model(
        monkeypatch,
        [
            tool_response("submit_answer", bad),
            tool_response("submit_answer", SUBMIT_212),
            tool_response("submit_answer", SUBMIT_213),
        ],
    )

    answer = run(pivot_b3v(), RunContext(cwd=tmp_path))

    # Refused, then provisional (212), then final (213): three calls.
    assert len(fake.requests) == 3
    assert answer.startswith("Submitted: 213.0")


@pytest.mark.parametrize("make", [pivot_b, pivot_bv2, pivot_b3p, pivot_b3t])
def test_other_arms_end_on_the_first_submission(
    make: object, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = use_fake_model(monkeypatch, [tool_response("submit_answer", SUBMIT_212)])

    answer = run(make(), RunContext(cwd=tmp_path))  # type: ignore[operator]

    assert answer.startswith("Submitted: 212.0")
    assert len(fake.requests) == 1
