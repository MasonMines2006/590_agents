"""PIPE (Physics-Informed Property Engine): the arm-B `steam_properties` tool.

The model gives two properties of water or steam (for example a pressure and a
temperature), each as (name, value, unit). The tool returns the full state from
IAPWS-IF97, the industrial steam-table standard, computed by the `iapws` package.

Why a typed tool instead of letting the model write `iapws` code in the shell:
- the arguments are checked one by one, with clear error messages the model can act on;
- units are converted by `pint`, so "psia" vs "MPa" or "F" vs "C" can't be mixed up;
- every call is logged as a tool call, so we can count how often the tool was used.

Ported (simplified) from Mason's `nureth22-physics-tools` server (steam.py, units.py).
Grading uses IAPWS-95, a *different* formulation, so the tool and the grader are
not the same code (IF97 matches IAPWS-95 to well under the 1% grading tolerance).

`iapws` and `pint` are only installed for arm B (`uv sync --extra pipe`), so they
are imported inside the functions that need them, never at module import time.
"""

import math
from functools import cache
from typing import Protocol, cast

# The five properties a caller may give, and the units accepted for each. Each
# unit maps to the name pint uses for it. Btu_it is the International Table BTU
# that steam tables use (1 Btu/lbm = 2.326 kJ/kg exactly); pint's plain "BTU" differs.
ACCEPTED_UNITS: dict[str, dict[str, str]] = {
    "pressure": {"psia": "psi", "psi": "psi", "kPa": "kPa", "MPa": "MPa", "bar": "bar"},
    "temperature": {
        "F": "degF",
        "degF": "degF",
        "°F": "degF",
        "C": "degC",
        "degC": "degC",
        "°C": "degC",
        "K": "K",
        "R": "degR",
        "degR": "degR",
    },
    "quality": {"": "", "fraction": ""},
    "enthalpy": {"Btu/lbm": "Btu_it/lb", "BTU/lbm": "Btu_it/lb", "kJ/kg": "kJ/kg"},
    "entropy": {
        "Btu/lbm-R": "Btu_it/(lb*degR)",
        "BTU/lbm-R": "Btu_it/(lb*degR)",
        "Btu/lbm-F": "Btu_it/(lb*degR)",  # a degree F *difference* equals a degree R
        "kJ/kg-K": "kJ/(kg*K)",
    },
}
# The unit iapws expects for each property (SI).
IAPWS_UNITS = {
    "pressure": "MPa",
    "temperature": "K",
    "enthalpy": "kJ/kg",
    "entropy": "kJ/(kg*K)",
    "quality": "",
}
# The keyword iapws.IAPWS97 uses for each property.
IAPWS_KEYWORDS = {
    "pressure": "P",
    "temperature": "T",
    "quality": "x",
    "enthalpy": "h",
    "entropy": "s",
}
SUPPORTED_PAIRS = [
    {"pressure", "temperature"},
    {"pressure", "quality"},
    {"temperature", "quality"},
    {"pressure", "enthalpy"},
    {"pressure", "entropy"},
]

# IF97 limits (IAPWS R7-97(2012), section 1): 273.15-1073.15 K up to 100 MPa.
# (Region 5 goes hotter at low pressure, but no GFE question needs it.)
T_MIN_K = 273.15
T_MAX_K = 1073.15
P_MAX_MPA = 100.0
P_CRIT_MPA = 22.064
T_CRIT_K = 647.096
SIGNIFICANT_FIGURES = 7


class SteamInputError(ValueError):
    """A mistake in the tool's arguments that the model can fix (sent back as JSON)."""

    def __init__(self, message: str, error_type: str) -> None:
        super().__init__(message)
        self.error_type = error_type

    def to_dict(self) -> dict[str, str]:
        return {"error": str(self), "error_type": self.error_type}


class Quantity(Protocol):
    """The part of a pint quantity this module uses (pint itself is loaded lazily)."""

    def to(self, unit: str) -> "Quantity": ...

    @property
    def magnitude(self) -> float: ...


class IF97State(Protocol):
    """The attributes of an iapws.IAPWS97 result that this module reads (SI units)."""

    T: float  # K
    P: float  # MPa
    h: float  # kJ/kg
    s: float  # kJ/(kg K)
    v: float  # m3/kg
    u: float  # kJ/kg
    x: float  # quality
    region: int
    status: int


@cache
def _quantity_factory() -> object:
    """pint's Quantity class from one shared registry, built on first use.

    @cache makes this run once, so every conversion shares one registry.
    """
    import pint

    return pint.UnitRegistry().Quantity


def convert(value: float, from_unit: str, to_unit: str) -> float:
    """Convert a plain number between two pint unit names ("" means dimensionless)."""
    if from_unit == to_unit:
        return value
    make_quantity = cast("type[Quantity]", _quantity_factory())
    quantity = make_quantity(value, from_unit)  # type: ignore[call-arg]
    return float(quantity.to(to_unit).magnitude)


def round_sig(value: float) -> float:
    """Round to a fixed number of significant figures so outputs are short and stable."""
    if value == 0 or not math.isfinite(value):
        return value
    return float(f"{value:.{SIGNIFICANT_FIGURES}g}")


def to_si(name: str, value: float, unit: str) -> float:
    """Check one (name, value, unit) input and return it in iapws's SI unit."""
    # The model's JSON may hold anything, so check the type even though the hint says float.
    raw = cast(object, value)
    if isinstance(raw, bool) or not isinstance(raw, int | float) or not math.isfinite(raw):
        raise SteamInputError(f"{name} must be a finite number, got {value!r}.", "invalid_input")
    if unit.strip().lower() == "psig":
        raise SteamInputError(
            "psig is a gauge pressure. Convert it to absolute first: psia = psig + 14.696.",
            "gauge_pressure",
        )
    units = ACCEPTED_UNITS[name]
    if unit.strip() not in units:
        raise SteamInputError(
            f"Unknown unit {unit!r} for {name}. Use one of: {', '.join(repr(u) for u in units)}.",
            "invalid_unit",
        )
    si_value = convert(float(value), units[unit.strip()], IAPWS_UNITS[name])
    check_range(name, si_value)
    return si_value


def check_range(name: str, si_value: float) -> None:
    """Refuse values IF97 does not cover, saying which limit was hit."""
    if name == "pressure" and not 0 < si_value <= P_MAX_MPA:
        raise SteamInputError(
            f"pressure must be above 0 and at most {P_MAX_MPA} MPa (14,504 psia).", "out_of_range"
        )
    if name == "temperature" and not T_MIN_K <= si_value <= T_MAX_K:
        raise SteamInputError(
            "temperature is outside the IF97 range of 32-1472 F (273.15-1073.15 K).",
            "out_of_range",
        )
    if name == "quality" and not 0 <= si_value <= 1:
        raise SteamInputError("quality must be between 0 and 1.", "out_of_range")


def solve_if97(**inputs: float) -> IF97State:
    """Call iapws, turning its failures into a SteamInputError the model can read."""
    from iapws import IAPWS97  # pyright: ignore[reportMissingTypeStubs]

    try:
        state = cast(IF97State, IAPWS97(**inputs))
    except (NotImplementedError, ValueError, ZeroDivisionError, OverflowError) as error:
        raise SteamInputError(f"IF97 could not solve {inputs}: {error}", "no_solution") from error
    temperature = getattr(state, "T", None)
    if getattr(state, "status", 0) != 1 or temperature is None or not math.isfinite(temperature):
        raise SteamInputError(f"IF97 could not solve {inputs}.", "no_solution")
    return state


def phase_of(state: IF97State, quality: float | None) -> str:
    """A plain-English phase name for the solved state."""
    if quality is not None and quality in (0.0, 1.0):
        return "saturated liquid" if quality == 0.0 else "saturated vapor"
    if int(state.region) == 4:
        return "two-phase mixture"
    if float(state.P) >= P_CRIT_MPA:
        return "supercritical fluid" if float(state.T) >= T_CRIT_K else "compressed liquid"
    saturation_k = float(solve_if97(P=float(state.P), x=0.0).T)
    return "compressed liquid" if float(state.T) < saturation_k else "superheated vapor"


def us_and_si(state: IF97State) -> dict[str, float]:
    """Every property of a solved state, in US units (as the GFE uses) and SI."""
    return {
        "pressure_psia": round_sig(convert(float(state.P), "MPa", "psi")),
        "pressure_MPa": round_sig(float(state.P)),
        "temperature_F": round_sig(convert(float(state.T), "K", "degF")),
        "temperature_C": round_sig(convert(float(state.T), "K", "degC")),
        "specific_enthalpy_Btu_per_lbm": round_sig(convert(float(state.h), "kJ/kg", "Btu_it/lb")),
        "specific_enthalpy_kJ_per_kg": round_sig(float(state.h)),
        "specific_entropy_Btu_per_lbmR": round_sig(
            convert(float(state.s), "kJ/(kg*K)", "Btu_it/(lb*degR)")
        ),
        "specific_entropy_kJ_per_kgK": round_sig(float(state.s)),
        "specific_volume_ft3_per_lbm": round_sig(convert(float(state.v), "m**3/kg", "ft**3/lb")),
        "specific_internal_energy_Btu_per_lbm": round_sig(
            convert(float(state.u), "kJ/kg", "Btu_it/lb")
        ),
    }


def saturation_at(pressure_mpa: float) -> dict[str, float]:
    """Saturation values at the state's pressure (useful for superheat, subcooling, quality)."""
    if pressure_mpa >= P_CRIT_MPA:
        return {}
    liquid = solve_if97(P=pressure_mpa, x=0.0)
    vapor = solve_if97(P=pressure_mpa, x=1.0)

    def btu(kj_per_kg: float) -> float:
        return round_sig(convert(kj_per_kg, "kJ/kg", "Btu_it/lb"))

    def btu_r(kj_per_kgk: float) -> float:
        return round_sig(convert(kj_per_kgk, "kJ/(kg*K)", "Btu_it/(lb*degR)"))

    return {
        "saturation_temperature_F": round_sig(convert(float(liquid.T), "K", "degF")),
        "hf_Btu_per_lbm": btu(float(liquid.h)),
        "hg_Btu_per_lbm": btu(float(vapor.h)),
        "hfg_Btu_per_lbm": btu(float(vapor.h) - float(liquid.h)),
        "sf_Btu_per_lbmR": btu_r(float(liquid.s)),
        "sg_Btu_per_lbmR": btu_r(float(vapor.s)),
        "vf_ft3_per_lbm": round_sig(convert(float(liquid.v), "m**3/kg", "ft**3/lb")),
        "vg_ft3_per_lbm": round_sig(convert(float(vapor.v), "m**3/kg", "ft**3/lb")),
    }


def steam_properties(
    input1: str, value1: float, unit1: str, input2: str, value2: float, unit2: str
) -> dict[str, object]:
    """The water/steam state fixed by two properties, from IAPWS-IF97.

    Raises SteamInputError (with a message for the model) for any bad input.
    """
    # Check the names first, then the pair, then each value and unit.
    for name in (input1, input2):
        if name not in ACCEPTED_UNITS:
            raise SteamInputError(
                f"Unknown input {name!r}. Use one of: {', '.join(ACCEPTED_UNITS)}.",
                "invalid_input",
            )
    if input1 == input2:
        raise SteamInputError(
            "Give two different properties (e.g. pressure and temperature).", "invalid_pair"
        )
    if {input1, input2} not in SUPPORTED_PAIRS:
        pairs = "; ".join(" + ".join(sorted(pair)) for pair in SUPPORTED_PAIRS)
        raise SteamInputError(f"Unsupported pair. Supported pairs: {pairs}.", "invalid_pair")
    first = to_si(input1, value1, unit1)
    second = to_si(input2, value2, unit2)

    keywords = {IAPWS_KEYWORDS[input1]: first, IAPWS_KEYWORDS[input2]: second}
    quality = keywords.get("x")
    if quality is not None and keywords.get("P", 0.0) > P_CRIT_MPA:
        raise SteamInputError(
            "A quality only exists below the critical pressure (3,200 psia).", "out_of_range"
        )
    state = solve_if97(**keywords)
    # (P, h) and (P, s) can land outside the valid temperature range.
    check_range("temperature", float(state.T))

    reported_quality: float | None = quality
    if quality is None and int(state.region) == 4:
        reported_quality = float(state.x)
    result: dict[str, object] = {
        "phase": phase_of(state, quality),
        "if97_region": int(state.region),
        "quality": None if reported_quality is None else round_sig(reported_quality),
        **us_and_si(state),
        **saturation_at(float(state.P)),
        "standard": "IAPWS-IF97 (python iapws)",
    }
    return result
