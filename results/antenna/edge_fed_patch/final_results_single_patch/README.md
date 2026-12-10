# Final results: single edge-fed CP patch (24 GHz)

Corner-truncated square patch on Rogers RO4350B (εr 3.66, h 0.168 mm), fed by a
microstrip line on the patch edge through a single-section transformer.
Simulated in openEMS (FDTD), script `antenna/openems/edge_fed_patch_24ghz.py`.

| Parameter | Value |
|---|---|
| Patch side L | 3.117 mm |
| Corner cut | 0.27 mm |
| Transformer | 94 Ω, 0.107 mm wide, 2.24 mm long |
| Feed line | 50 Ω, 0.368 mm wide |

| Result | Value |
|---|---|
| Axial ratio (broadside) | 0.13 dB at 24.125 GHz, < 3 dB from 24.05 to 24.20 GHz |
| S11 (50 Ω) | −13.8 / −16.7 / −14.6 dB at 24.000 / 24.125 / 24.250 GHz; −10 dB band 23.89–24.38 GHz |
| Input impedance at f0 | 38.4 + j5.7 Ω |
| Gain | 5.98 dBic LHCP at broadside, XPD 42.6 dB |
| HPBW | 91° (φ = 0°), 77° (φ = 90°) |

Files: `s11.png`, `zin.png` (with Smith chart), `axial_ratio.png`, `pattern.png`,
`geometry_mesh.png`, `s11.s1p` (Touchstone), `summary.json`, `edge_feed_log.csv`
(all 4 tuning runs).

Note: the radiation efficiency in `summary.json` is not valid for this model (the
feed line crosses the NF2FF box, so guided power is counted as radiated). Gain and
axial ratio do not depend on it.
