# steam-properties: valid inputs, units and a worked example for the steam_properties tool

## What the tool does

`steam_properties` returns the water/steam state (IAPWS-IF97) fixed by **two** properties.
Each property is given as three fields: `inputN` (its name), `valueN` (a number), `unitN`.

## Valid pairs

| Pair | Typical use |
|---|---|
| pressure + temperature | compressed liquid or superheated steam |
| pressure + quality | saturated mixture at a known pressure (quality 0 = sat. liquid, 1 = sat. vapor) |
| temperature + quality | saturated mixture at a known temperature |
| pressure + enthalpy | after throttling (h stays the same), or a known heat balance |
| pressure + entropy | ideal (isentropic) turbine or pump outlet |

## Units

| Property | Units accepted |
|---|---|
| pressure | `psia`, `kPa`, `MPa`, `bar` (absolute only: psia = psig + 14.696) |
| temperature | `F`, `C`, `K`, `R` |
| quality | `""` (a fraction from 0 to 1) |
| enthalpy | `Btu/lbm`, `kJ/kg` |
| entropy | `Btu/lbm-R`, `kJ/kg-K` |

## What comes back

`phase`, `if97_region`, `quality`, P, T, h, s, v, u (US and SI), and, below the critical
pressure, the saturation values **at that pressure**: `saturation_temperature_F`, `hf`, `hg`,
`hfg`, `sf`, `sg`, `vf`, `vg`. Errors come back as JSON `{"error": ..., "error_type": ...}`:
read the message, fix the input, and call again.

## Worked example: ideal turbine expansion

Saturated steam at 1000 psia expands isentropically to 1 psia. Find the exit quality.

1. Inlet: `pressure 1000 psia` + `quality 1 ""` → `specific_entropy_Btu_per_lbmR` = 1.3906.
2. Outlet: `pressure 1 psia` + `entropy 1.3906 Btu/lbm-R` → `quality` ≈ 0.68.

Other patterns: superheat = T − `saturation_temperature_F`; subcooling = `saturation_temperature_F` − T;
heat added = m × (h_out − h_in); for an actual turbine, h_out = h_in − efficiency × (h_in − h_out,ideal).
Use python3 in the shell for the arithmetic, then submit_answer with the unit the question asks for.
