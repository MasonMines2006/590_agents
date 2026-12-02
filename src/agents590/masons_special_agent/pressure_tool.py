"""convert_pressure: a small typed helper for the B3t/B3v arms (exploratory, Dec 2 2026).

Why it exists: the steam_properties tool takes absolute pressure only (psia, kPa, ...).
GFE questions also give gauge pressure (psig) and condenser pressure in inches of
mercury, either absolute or as a vacuum (how far BELOW atmospheric). In the B runs the
models converted those by hand and got 8 answers wrong, for example by giving the tool
"1.92 psia" for 1.92 inches Hg absolute, or by using 1 inch Hg = 0.5 psi.

Everything goes through psia:
    psia     = psig + atmosphere
    psia     = inches Hg absolute x 0.4911541
    psia     = atmosphere - inches Hg vacuum x 0.4911541

No pint and no iapws, so the helper needs nothing the arm doesn't already have.
"""

import json
import math

from openai.types.responses import FunctionToolParam

# Exact definitions, the same ones pint uses (and so the benchmark's keys):
# 1 psi = 1 lbf / in^2; 1 inch Hg = 1 inch of mercury (13,595.1 kg/m^3) under standard gravity.
PA_PER_PSI = 4.4482216152605 / 0.0254**2  # 6894.757 Pa
PA_PER_INHG = 0.0254 * 13_595.1 * 9.80665  # 3386.389 Pa
PSI_PER_INHG = PA_PER_INHG / PA_PER_PSI  # 0.4911541
# One standard atmosphere, 101.325 kPa, in psia (14.69595).
STANDARD_ATMOSPHERE_PSIA = 101_325 / PA_PER_PSI
PRESSURE_UNITS = ["psia", "psig", "inHg_abs", "inHg_vac"]
SIGNIFICANT_FIGURES = 7

CONVERT_PRESSURE_TOOL: FunctionToolParam = {
    "type": "function",
    "name": "convert_pressure",
    "description": (
        "Convert a pressure between psia, psig, inHg_abs (inches of mercury, absolute) and "
        "inHg_vac (inches of mercury vacuum, i.e. below atmospheric). Uses 1 inch Hg = "
        "0.4911541 psi. Gauge and vacuum readings need the atmospheric pressure: give the "
        "value the question states, or null for the standard 14.696 psia."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "value": {"type": "number"},
            "from_unit": {"type": "string", "enum": PRESSURE_UNITS},
            "to_unit": {"type": "string", "enum": PRESSURE_UNITS},
            "atmosphere_psia": {
                "type": ["number", "null"],
                "description": "Atmospheric pressure in psia; null means 14.696 psia",
            },
        },
        "required": ["value", "from_unit", "to_unit", "atmosphere_psia"],
        "additionalProperties": False,
    },
    "strict": True,
}


class PressureInputError(ValueError):
    """A mistake the model can fix; sent back to it as a JSON error."""


def _finite_number(name: str, raw: object) -> float:
    """raw as a float, or PressureInputError. (bool is an int in Python, so refuse it.)"""
    if isinstance(raw, bool) or not isinstance(raw, int | float) or not math.isfinite(raw):
        raise PressureInputError(f"{name} must be a finite number, got {raw!r}.")
    return float(raw)


def to_psia(value: float, unit: str, atmosphere_psia: float) -> float:
    """Any supported pressure, as absolute psi."""
    if unit == "psia":
        return value
    if unit == "psig":
        return value + atmosphere_psia
    if unit == "inHg_abs":
        return value * PSI_PER_INHG
    if unit == "inHg_vac":
        return atmosphere_psia - value * PSI_PER_INHG
    raise PressureInputError(f"Unknown unit {unit!r}. Use one of: {', '.join(PRESSURE_UNITS)}.")


def from_psia(psia: float, unit: str, atmosphere_psia: float) -> float:
    """Absolute psi, as any supported unit (the inverse of to_psia)."""
    if unit == "psia":
        return psia
    if unit == "psig":
        return psia - atmosphere_psia
    if unit == "inHg_abs":
        return psia / PSI_PER_INHG
    if unit == "inHg_vac":
        return (atmosphere_psia - psia) / PSI_PER_INHG
    raise PressureInputError(f"Unknown unit {unit!r}. Use one of: {', '.join(PRESSURE_UNITS)}.")


def convert_pressure(args: dict[str, object]) -> dict[str, object]:
    """Check the arguments, convert, and say which atmosphere and factor were used."""
    value = _finite_number("value", args.get("value"))
    from_unit = str(args.get("from_unit"))
    to_unit = str(args.get("to_unit"))
    raw_atmosphere = args.get("atmosphere_psia")
    if raw_atmosphere is None:
        atmosphere = STANDARD_ATMOSPHERE_PSIA
    else:
        atmosphere = _finite_number("atmosphere_psia", raw_atmosphere)
        if not 0 < atmosphere <= 20:
            raise PressureInputError("atmosphere_psia should be about 14.7 (between 0 and 20).")

    psia = to_psia(value, from_unit, atmosphere)
    if psia <= 0:
        raise PressureInputError(
            f"{value} {from_unit} is not above zero absolute pressure at {atmosphere:.4g} psia "
            "atmospheric. Check the reading and its unit."
        )
    result = from_psia(psia, to_unit, atmosphere)
    return {
        "value": float(f"{result:.{SIGNIFICANT_FIGURES}g}"),
        "unit": to_unit,
        "pressure_psia": float(f"{psia:.{SIGNIFICANT_FIGURES}g}"),
        "atmosphere_psia": float(f"{atmosphere:.{SIGNIFICANT_FIGURES}g}"),
        "psi_per_inHg": float(f"{PSI_PER_INHG:.{SIGNIFICANT_FIGURES}g}"),
    }


def run_convert_pressure(args: dict[str, object]) -> str:
    """The tool call: JSON text with the result, or an error the model can act on."""
    try:
        return json.dumps(convert_pressure(args))
    except PressureInputError as error:
        return json.dumps({"error": str(error), "error_type": "invalid_input"})
