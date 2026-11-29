PRINTED STEAM TABLES (IAPWS-IF97, US customary units)

saturated_by_temperature.txt  saturation properties at round temperatures (32-705 F)
saturated_by_pressure.txt     saturation properties at round pressures (0.2-3200 psia)
superheated.txt               v, h, s at round pressure/temperature pairs, for
                              superheated steam and compressed liquid

Columns: f = saturated liquid, g = saturated vapor, fg = g - f (e.g. hfg = hg - hf).
Mixture of quality x: h = hf + x * hfg, s = sf + x * sfg, v = vf + x * (vg - vf).
Pressures are absolute (psia = psig + 14.696). Interpolate linearly between rows.
