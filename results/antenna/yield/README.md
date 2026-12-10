# Yield analysis of the 4x4 ring CP array (v2b)

How robust the frozen 4x4 design (RO4350B 0.168 mm, patch L = 3.108 mm, cut 0.27 mm,
94 ohm x 2.24 mm transformers, two-level sequential-rotation ring feed) is to PCB
fabrication tolerances.

## Method

1. **Full-wave reference.** The 4x4 v2b openEMS run (`results/antenna/array_4x4_ring_v2b/`)
   is the nominal "truth": S11, LHCP/RHCP far field and incident power vs frequency.
2. **Patch sensitivities, full wave** (`antenna/openems/yield_patch_sensitivity.py`,
   8 openEMS runs, results in `patch/` and `patch_sensitivity.csv`). The edge-fed element
   was run one parameter at a time: Dk +/-0.05, h +/-18 um, etching +/-20 um on every
   copper dimension, and 35 um lossy copper instead of PEC. Line widths stay as drawn.
   The CP-resonance shifts are:

   | Parameter | Shift |
   |---|---|
   | Dk | -3.25 GHz/unit |
   | h | -6.25 GHz/mm |
   | Copper dimensions | -6.9 GHz/mm |
   | Real copper | -25 MHz and -0.30 dB |

3. **Circuit model of the array** (`antenna/yield/yield_montecarlo.py`).
   - Microstrip sections are ABCD cascades with Hammerstad-Jensen Z0 and eps_eff,
     conductor loss R_s/(Z0 w), and the measured 9 deg/segment ring-junction excess.
   - The loads are the 16 active patch impedances from the openEMS port run, each behind
     its transformer.
   - The far field is the sum of the 16 element fields with sequential rotation, at
     broadside.
4. **Embedded element.** The single-patch response is corrected so that the nominal
   model reproduces the full-wave 4x4. Mutual coupling widens the element response in
   the array. The bare isolated patch is kept as a pessimistic bound (files in this
   folder's root).
5. **Delta calibration.** Each board = full-wave v2b + (perturbed model - nominal model).
6. **Monte Carlo, 10 000 boards per case.**
   - Global per-board Gaussian Dk, h and etching. The tolerance is taken as 3 sigma in the
     baseline case and as 1 sigma in the stress case.
   - Plus an independent local sigma = 2 um on every patch, transformer and line section.
   - Copper loss is counted once.
7. **Pass criterion.** At every frequency of the band: S11 < -10 dB, AR < 3 dB, and
   realized co-pol LHCP gain >= threshold.
8. **Extra analyses.** Tornado (one parameter at +/- tolerance), extreme corners, and a
   what-if with recentred patches.

Tolerances: Dk +/-0.05 is the RO4350B design-Dk tolerance. **h +/-18 um, etching
+/-20 um and the 2 um local sigma are typical values, not yet verified with the
fab (Multi-CB) or the laminate datasheet.**

## Results

| Case (folder) | Band | S11 | AR | G>=12 | G>=13 | G>=13.5 | G>=14 dBic |
|---|---|---|---|---|---|---|---|
| **embedded, 3 sigma** (`mc_embedded_chirp/`) | **24.05-24.25 (chirp)** | 100 % | 99.9 % | 99.7 % | **91 %** | 64 % | 14 % |
| embedded, 1 sigma stress (same folder) | 24.05-24.25 | 99.8 % | 92 % | 75 % | 51 % | 29 % | 6 % |
| embedded, 3 sigma (`mc_embedded/`) | 24.00-24.25 | 100 % | 99.8 % | 99 % | 81 % | 46 % | 5.5 % |
| isolated element, 3 sigma (root) | 24.00-24.25 | 100 % | 99.9 % | 98 % | 71 % | 36 % | 3 % |

Nominal minimum in-band gain with copper:

| Band | Gain |
|---|---|
| Chirp band | 14.62 dBic |
| 24.00-24.25 GHz | 14.34 dBic |

**Dk is the most critical tolerance.**

What-if, patches recentred, not adopted (the design is frozen at L = 3.108 mm):

| Folder | Shift | L | Gain | Yield at 13 dBic |
|---|---|---|---|---|
| `mc_embedded_chirp_recentred_m25MHz/` | -25 MHz | 3.112 mm | +0.12 dB | 94 % |
| `mc_embedded_recentred_m50MHz/` | -50 MHz | 3.115 mm | - | 89 % (on 24.00-24.25) |

Reproduce:

    python antenna/yield/yield_montecarlo.py --prepare
    python antenna/yield/yield_montecarlo.py --element embedded --band 24.05 24.25 --out-tag chirp

## Gain budget and feed losses (v2b, 24.125 GHz)

From `antenna/yield/feed_loss_breakdown.py` and `results/antenna/feed/loss_breakdown_v2b/`.
The budget is anchored on the full-wave run. The circuit model splits the feed losses.

| Item | dB |
|---|---|
| Aperture limit 4 pi A / lambda^2 (16 cells of 7.5 mm) | 18.6 dBi |
| Directivity shortfall (coupling, finite ground, feed radiation) | -1.05 |
| Patches, dielectric loss (h = 0.168 mm, high Q) | -1.02 |
| Feed lines, copper 35 um | -0.85 |
| Feed lines, dielectric (tan d 0.0037) | -0.50 |
| Patches, copper | -0.30 |
| Mismatch + cross-pol | -0.06 |
| **Realized co-pol gain with copper** | **14.9 dBic** |

The feed loses 1.35 dB in total. The main input line (11.6 mm) costs 0.36 dB and the
central-ring 50 ohm lines 0.27 dB; the rings themselves cost less than 0.1 dB each.
The largest recoverable item is the patch dielectric loss: a thicker or lower-loss
laminate would gain about 0.8-1 dB. A shorter input line, with the RF chip next to the
array, would gain up to 0.3 dB.
