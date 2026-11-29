"""Tests for PIPE, the arm-B `steam_properties` tool (IAPWS-IF97 through `iapws`).

Expected values are standard printed steam-table numbers (US units), so a
wrong unit conversion or a swapped input would show up as a clear miss.
"""

import asyncio
import json
from pathlib import Path

import pytest
from fake_model import tool_response, use_fake_model

from agents590.contracts import RunContext
from agents590.masons_special_agent.arms import pivot_b
from agents590.masons_special_agent.pipe import SteamInputError, steam_properties


def state(**inputs: object) -> dict[str, object]:
    """Call the tool with two (name, value, unit) inputs given as keyword triples."""
    return steam_properties(**inputs)  # type: ignore[arg-type]


def test_atmospheric_saturated_vapor() -> None:
    result = state(
        input1="pressure", value1=14.696, unit1="psia", input2="quality", value2=1.0, unit2=""
    )

    assert result["temperature_F"] == pytest.approx(212.0, abs=0.1)
    assert result["specific_enthalpy_Btu_per_lbm"] == pytest.approx(1150.3, abs=0.3)
    assert result["phase"] == "saturated vapor"


def test_superheated_state_reports_the_saturation_temperature_at_its_pressure() -> None:
    # The GFE superheat question: 310 psia and 630 F. Tsat(310 psia) is about 420.4 F.
    result = state(
        input1="pressure", value1=310, unit1="psia", input2="temperature", value2=630, unit2="F"
    )

    assert result["phase"] == "superheated vapor"
    assert result["if97_region"] == 2
    assert result["saturation_temperature_F"] == pytest.approx(420.4, abs=0.2)


def test_pressure_and_enthalpy_give_quality() -> None:
    # 1000 psia: hf = 542.4, hg = 1192.4 Btu/lbm, so h = 867.4 is about 50% quality.
    result = state(
        input1="pressure",
        value1=1000,
        unit1="psia",
        input2="enthalpy",
        value2=867.4,
        unit2="Btu/lbm",
    )

    assert result["phase"] == "two-phase mixture"
    assert result["quality"] == pytest.approx(0.50, abs=0.01)


def test_si_inputs_are_converted_with_pint() -> None:
    us = state(
        input1="pressure", value1=1000, unit1="psia", input2="temperature", value2=500, unit2="F"
    )
    si = state(
        input1="pressure",
        value1=6.894757,
        unit1="MPa",
        input2="temperature",
        value2=260.0,
        unit2="C",
    )

    assert si["specific_enthalpy_Btu_per_lbm"] == pytest.approx(
        us["specific_enthalpy_Btu_per_lbm"], rel=1e-4
    )
    assert si["phase"] == us["phase"] == "compressed liquid"


def test_entropy_input_for_an_isentropic_expansion() -> None:
    inlet = state(
        input1="pressure", value1=1000, unit1="psia", input2="quality", value2=1.0, unit2=""
    )
    outlet = state(
        input1="pressure",
        value1=1,
        unit1="psia",
        input2="entropy",
        value2=inlet["specific_entropy_Btu_per_lbmR"],
        unit2="Btu/lbm-R",
    )

    assert outlet["phase"] == "two-phase mixture"
    assert 0.6 < outlet["quality"] < 0.8  # type: ignore[operator]


@pytest.mark.parametrize(
    ("inputs", "message"),
    [
        (
            {"input1": "temperature", "value1": 5000, "unit1": "F"},
            "outside the IF97 range",
        ),
        ({"input1": "pressure", "value1": -5, "unit1": "psia"}, "must be above 0"),
        ({"input1": "pressure", "value1": 100, "unit1": "psig"}, "gauge pressure"),
        ({"input1": "pressure", "value1": 100, "unit1": "furlongs"}, "Unknown unit"),
        ({"input1": "volume", "value1": 1, "unit1": "ft3/lbm"}, "Unknown input"),
        ({"input1": "quality", "value1": 1.4, "unit1": ""}, "between 0 and 1"),
    ],
)
def test_clear_errors_for_bad_inputs(inputs: dict[str, object], message: str) -> None:
    second = {"input2": "temperature", "value2": 500, "unit2": "F"}
    if inputs["input1"] == "temperature":
        second = {"input2": "pressure", "value2": 100, "unit2": "psia"}

    with pytest.raises(SteamInputError, match=message):
        state(**inputs, **second)


def test_the_same_property_twice_is_refused() -> None:
    with pytest.raises(SteamInputError, match="two different properties"):
        state(input1="pressure", value1=1, unit1="psia", input2="pressure", value2=2, unit2="psia")


def test_unsupported_pair_is_refused() -> None:
    with pytest.raises(SteamInputError, match="Supported pairs"):
        state(
            input1="enthalpy",
            value1=1000,
            unit1="Btu/lbm",
            input2="entropy",
            value2=1.5,
            unit2="Btu/lbm-R",
        )


def test_agent_returns_tool_errors_as_json_to_the_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad = {
        "input1": "pressure",
        "value1": 100,
        "unit1": "psig",
        "input2": "quality",
        "value2": 1,
        "unit2": "",
    }
    fake = use_fake_model(
        monkeypatch,
        [
            tool_response("steam_properties", bad),
            tool_response("submit_answer", {"value": 1.0, "unit": "x", "flagged": False}),
        ],
    )

    asyncio.run(pivot_b().run("q", RunContext(cwd=tmp_path)))

    # The first tool output in the conversation is the steam tool's reply.
    outputs = [
        item["output"]
        for item in fake.requests[1]["input"]  # type: ignore[union-attr]
        if isinstance(item, dict) and item.get("type") == "function_call_output"
    ]
    error = json.loads(outputs[0])
    assert error["error_type"] == "gauge_pressure"
