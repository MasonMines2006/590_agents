"""Write the printed steam tables that arm A2 reads (IAPWS-IF97, US units).

These play the part of the steam tables an NRC GFE candidate is handed: fixed
rows on a standard grid, rounded like a printed book, so the agent has to look
values up and interpolate. They are generated once and committed, so every A2
run reads exactly the same files.

Run from the repo root (needs the dev install, which has iapws and pint):
    uv run python scripts/make_steam_tables.py
"""

from pathlib import Path
from typing import Any

from iapws import IAPWS97  # pyright: ignore[reportMissingTypeStubs]

OUT = Path(__file__).resolve().parents[1] / "src/agents590/masons_special_agent/steam_tables"

# Unit conversions (exact definitions; Btu is the International Table Btu).
KJ_PER_KG_PER_BTU_PER_LBM = 2.326
KJ_PER_KGK_PER_BTU_PER_LBMR = 4.1868
M3_PER_KG_PER_FT3_PER_LBM = 0.3048**3 / 0.45359237
MPA_PER_PSI = 0.006894757293168361

SAT_TEMPERATURES_F = sorted([32, 35, 40, 45, 50, *range(60, 701, 10), 212, 705])
SAT_PRESSURES_PSIA = [
    0.2, 0.5, 1, 2, 3, 4, 5, 6, 8, 10, 14.696, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90,
    100, 120, 140, 160, 180, 200, 250, 300, 350, 400, 450, 500, 550, 600, 700, 800, 900,
    *range(1000, 3201, 100),
]  # fmt: skip
SUPERHEAT_PRESSURES_PSIA = [
    1, 5, 10, 14.696, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200, 250, 300, 350, 400,
    450, 500, 600, 700, 800, 900, 1000, 1100, 1200, 1400, 1600, 1800, 2000, 2250, 2500,
    3000, 3500, 4000, 5000,
]  # fmt: skip
SUPERHEAT_TEMPERATURES_F = list(range(100, 1501, 50))


def f_to_k(t_f: float) -> float:
    return (t_f - 32.0) / 1.8 + 273.15


def k_to_f(t_k: float) -> float:
    return (t_k - 273.15) * 1.8 + 32.0


def us(state: Any) -> dict[str, float]:  # noqa: ANN401 (iapws has no type hints)
    """The properties of one iapws state, converted to US units."""
    return {
        "T": k_to_f(float(state.T)),
        "P": float(state.P) / MPA_PER_PSI,
        "v": float(state.v) / M3_PER_KG_PER_FT3_PER_LBM,
        "h": float(state.h) / KJ_PER_KG_PER_BTU_PER_LBM,
        "s": float(state.s) / KJ_PER_KGK_PER_BTU_PER_LBMR,
    }


def fmt_pressure(p: float) -> str:
    """Round a pressure the way printed tables do (fewer decimals for bigger numbers)."""
    for limit, decimals in ((1, 5), (10, 4), (100, 2), (1000, 1)):
        if p < limit:
            return f"{p:.{decimals}f}"
    return f"{p:.0f}"


def fmt_signed(value: float, decimals: int) -> str:
    """Format a number, printing a tiny negative (like -0.00002) as plain zero."""
    text = f"{value:.{decimals}f}"
    return text.lstrip("-") if float(text) == 0 else text


def fmt_volume(v: float) -> str:
    return f"{v:.5f}" if v < 0.1 else f"{v:.4g}"


def by_pressure() -> str:
    lines = [
        "SATURATED WATER AND STEAM, BY PRESSURE",
        "Units: P psia, T degF, v ft3/lbm, h Btu/lbm, s Btu/lbm-R. Source: IAPWS-IF97.",
        "",
        "  ".join(
            cell.rjust(10)
            for cell in ["P", "Tsat", "vf", "vg", "hf", "hfg", "hg", "sf", "sfg", "sg"]
        ),
    ]
    for p in SAT_PRESSURES_PSIA:
        p_mpa = min(p * MPA_PER_PSI, 22.0639)
        f, g = us(IAPWS97(P=p_mpa, x=0.0)), us(IAPWS97(P=p_mpa, x=1.0))
        cells = [
            fmt_pressure(p),
            f"{f['T']:.2f}",
            fmt_volume(f["v"]),
            fmt_volume(g["v"]),
            fmt_signed(f["h"], 2),
            f"{g['h'] - f['h']:.1f}",
            f"{g['h']:.1f}",
            fmt_signed(f["s"], 4),
            f"{g['s'] - f['s']:.4f}",
            f"{g['s']:.4f}",
        ]
        lines.append("  ".join(cell.rjust(10) for cell in cells))
    return "\n".join(lines) + "\n"


def by_temperature_rows() -> str:
    lines = [
        "SATURATED WATER AND STEAM, BY TEMPERATURE",
        "Units: T degF, P psia, v ft3/lbm, h Btu/lbm, s Btu/lbm-R. Source: IAPWS-IF97.",
        "",
        "  ".join(
            cell.rjust(10)
            for cell in ["T", "Psat", "vf", "vg", "hf", "hfg", "hg", "sf", "sfg", "sg"]
        ),
    ]
    for t_f in SAT_TEMPERATURES_F:
        t_k = min(f_to_k(t_f), 647.095)
        f, g = us(IAPWS97(T=t_k, x=0.0)), us(IAPWS97(T=t_k, x=1.0))
        cells = [
            str(t_f),
            fmt_pressure(f["P"]),
            fmt_volume(f["v"]),
            fmt_volume(g["v"]),
            fmt_signed(f["h"], 2),
            f"{g['h'] - f['h']:.1f}",
            f"{g['h']:.1f}",
            fmt_signed(f["s"], 4),
            f"{g['s'] - f['s']:.4f}",
            f"{g['s']:.4f}",
        ]
        lines.append("  ".join(cell.rjust(10) for cell in cells))
    return "\n".join(lines) + "\n"


def superheated() -> str:
    lines = [
        "SUPERHEATED STEAM AND COMPRESSED WATER",
        "Units: T degF, v ft3/lbm, h Btu/lbm, s Btu/lbm-R. Source: IAPWS-IF97.",
        "Each block is one pressure. Phase: 'liq' = compressed liquid, 'vap' = superheated.",
        "",
    ]
    for p in SUPERHEAT_PRESSURES_PSIA:
        p_mpa = p * MPA_PER_PSI
        if p_mpa < 22.064:
            t_sat = k_to_f(float(IAPWS97(P=p_mpa, x=0.0).T))
            lines.append(f"P = {fmt_pressure(p)} psia   (Tsat = {t_sat:.2f} F)")
        else:
            lines.append(f"P = {fmt_pressure(p)} psia   (above the critical pressure)")
            t_sat = float("nan")
        lines.append("  ".join(cell.rjust(9) for cell in ["T", "phase", "v", "h", "s"]))
        for t_f in SUPERHEAT_TEMPERATURES_F:
            state = us(IAPWS97(P=p_mpa, T=f_to_k(t_f)))
            phase = "vap" if t_f > t_sat else "liq"
            cells = [
                str(t_f),
                phase,
                fmt_volume(state["v"]),
                f"{state['h']:.1f}",
                f"{state['s']:.4f}",
            ]
            lines.append("  ".join(cell.rjust(9) for cell in cells))
        lines.append("")
    return "\n".join(lines)


README = """PRINTED STEAM TABLES (IAPWS-IF97, US customary units)

saturated_by_temperature.txt  saturation properties at round temperatures (32-705 F)
saturated_by_pressure.txt     saturation properties at round pressures (0.2-3200 psia)
superheated.txt               v, h, s at round pressure/temperature pairs, for
                              superheated steam and compressed liquid

Columns: f = saturated liquid, g = saturated vapor, fg = g - f (e.g. hfg = hg - hf).
Mixture of quality x: h = hf + x * hfg, s = sf + x * sfg, v = vf + x * (vg - vf).
Pressures are absolute (psia = psig + 14.696). Interpolate linearly between rows.
"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "README.txt").write_text(README)
    (OUT / "saturated_by_temperature.txt").write_text(by_temperature_rows())
    (OUT / "saturated_by_pressure.txt").write_text(by_pressure())
    (OUT / "superheated.txt").write_text(superheated())
    print(f"wrote 4 files to {OUT}")


if __name__ == "__main__":
    main()
