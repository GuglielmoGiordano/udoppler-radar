# The antenna: a 24 GHz circularly polarized 4x4 patch array, from one patch to a yield study

This page tells the design story of the radar's antenna: what was built, why each choice
was made, what it costs, and how the final design was checked against fabrication
tolerances. All numbers come from full-wave openEMS (FDTD) simulations or from circuit
models calibrated on them. Every script and raw result is in the repo
(`antenna/openems/`, `antenna/yield/`, `results/antenna/`).

<p align="center">
  <img src="../results/antenna/feed/layout_ring_4x4_d7.50.png" width="520"><br>
  <em>Figure 1. Final 4x4 layout: four ring-fed 2x2 sequential-rotation sub-arrays, fed by a central
  ring (two-level sequential rotation). Colours are line impedances.</em>
</p>

## Final design at a glance

Fig. 1 shows the layout and Fig. 2 the radiation pattern.

| | Value |
|---|---|
| Frequency | 24.05–24.25 GHz (ISM / SRD band, FMCW chirp) |
| Polarization | LHCP |
| Laminate | Rogers RO4350B, h = 0.168 mm (6.6 mil), εr 3.66 |
| Aperture | 16 corner-truncated patches, pitch 7.5 mm (0.60 λ0), ~30 x 30 mm |
| S11 (50 Ω) | −17.6 / −19.1 / −19.9 dB at 24.00 / 24.125 / 24.25 GHz; −10 dB band 23.30–25.18 GHz |
| Axial ratio | 0.12 dB at 24.125 GHz; < 3 dB from 23.43 to 24.78 GHz |
| Realized gain | 16.0 dBic (lossless copper), **~14.9 dBic with 35 µm copper** |
| Directivity / efficiency | 17.6 dBi / 70.5 % (dielectric loss) |
| Beamwidth / side lobes | HPBW 22° (E), 21° (H); SLL −15.0 / −13.4 dB |
| Cross-pol (XPD) | 43.5 dB at broadside |
| Fabrication yield | 91 % of boards ≥ 13 dBic over the chirp band (Monte Carlo, 10 000 boards) |

<p align="center">
  <img src="../results/antenna/array_4x4_ring_v2b/ff_E_H_polar.png" width="760"><br>
  <em>Figure 2. Realized gain in the E and H planes at 24.125 GHz, LHCP co-pol vs RHCP cross-pol,
  with the −3 dB points marked.</em>
</p>

---

## 1. Requirements that drove the design

The radar is a low-cost FMCW node that detects small drones (RCS ≈ 0.01 m²) and
classifies them by rotor micro-Doppler ([design rationale](design_rationale.md)). For the
antenna that means:

- **Gain is range.** Range grows with the fourth root of Gt·Gr, so every dB of antenna gain
  matters on a 6 dBm transceiver (Infineon BGT24LTR11).
- **But Tx gain is capped by regulation.** EU SRD at 24 GHz allows 100 mW EIRP (20 dBm).
  With the chip at full power (~6 dBm), the transmit antenna can have at most ~14 dBic
  if there is no attenuator. The target was therefore **≈13–15 dBic realized**, not
  "as much as possible".
- **Fixed sector beam** of about 20–30°: no beam steering, by design.
- **Buildable at a prototype PCB fab** (Multi-CB): single RF layer, no vias in the
  radiating structure, standard line widths.
- **Robust to tolerances**, because nothing will be measured on a VNA. The design has to
  work "as simulated" on the first board.

## 2. Key choices and their trade-offs

### Circular polarization
A small drone shows up at any roll angle, and the rotor blades rotate. With linear
polarization the return fades whenever the target's dominant scattering direction is
orthogonal to the antenna. CP makes the link insensitive to target orientation, and it
also removes the need to align Tx and Rx boards.

- **Cost:** about 3 dB of polarization "loss" on purely linear targets.
- **Caveat:** a single specular bounce reverses the handedness. That is a reason to
  consider an RHCP receiver (a mirrored patch, no extra design effort) once targets are
  measured.

### Laminate: thin RO4350B instead of FR4
FR4 has tanδ ≈ 0.02 at 24 GHz and an εr that wanders with the batch. It would cost
several dB in the feed alone. RO4350B (tanδ 0.0037, controlled εr) is the standard
low-cost RF laminate. The thin 0.168 mm core keeps a 50 Ω line at 0.37 mm, which fits
the transceiver's QFN pads and suppresses surface waves.

- **Cost of thin:** the patch has a high Q. It loses about 1 dB in the dielectric
  (section 8), and its CP bandwidth is narrow.
- That narrow bandwidth is exactly why sequential rotation (below) was needed.

### Element: edge-fed, corner-truncated patch
A single-feed CP patch: the two truncated corners split the fundamental mode into two
orthogonal modes in quadrature. It is fed from the edge through a 94 Ω quarter-wave
transformer.

- I compared it with a probe-fed version: 6.6 dBic, but it needs a via into every patch.
  The edge feed keeps everything on one layer.
- Final element (standalone, Fig. 3): L = 3.117 mm, cut 0.27 mm. AR 0.13 dB, S11 −16.7 dB,
  5.98 dBic, HPBW 91° / 77°.

<p align="center">
  <img src="../results/antenna/edge_fed_patch/final_results_single_patch/geometry_mesh.png" width="380">
  <img src="../results/antenna/edge_fed_patch/final_results_single_patch/axial_ratio.png" width="380"><br>
  <em>Figure 3. Single edge-fed CP patch: geometry with the FDTD mesh, and axial ratio. The CP
  band of one thin patch is only ~150 MHz wide.</em>
</p>

### Array: 4x4 with 0.60 λ0 pitch
A 4x4 gives the right gain. The aperture limit is 18.6 dBi, about 16 dBic after
practical losses. The 7.5 mm pitch is a compromise:

- wider spacing raises gain per element and leaves room for the feed;
- spacing above ~0.7 λ0 starts to raise grating lobes and side lobes.

### Sequential rotation (SR), in two levels
Each 2x2 sub-array rotates its patches by 0/90/180/270° and feeds them with matching
phases. This is the sequential-rotation technique of Huang [1] and Hall et al. [2], [3]. With
CP elements, as here, it mainly cleans up the residual AR of each element [6], [8]. This does three things:

- the residual linear components of the four elements cancel, so the array AR is much
  better and much wider-band than the element's;
- feed amplitude and phase errors turn into small AR errors instead of large ones;
- reflections from the patches partly cancel at the input, which widens the S11 band.

The 4x4 repeats the trick one level up: the four 2x2 blocks are themselves rotated and
phased. Effect: element AR band 24.05–24.20 GHz → array AR band 23.43–24.78 GHz.

### Feed: series ring instead of a corporate T-junction tree
I first built the classic corporate feed: T-junctions plus delay lines for the
90° steps. Then I replaced it with a series ring that taps each element at a quarter
guided wavelength from the previous one, so the SR phase progression comes from the
ring itself.

**Port equivalent circuit.** Fig. 4 shows one 2x2 sub-array of the final design, as microstrip
sections:

- **Port 1** is the sub-array input. A 50 Ω line and a 35 Ω quarter-wave section match it
  to the ring.
- **The ring** is three sections of ~81° each. With the ~9° that each junction adds, every
  section is 90°, so consecutive taps are 90° apart.
- **Ports 2–5** are the four patch ports in ring order. Ports 2–4 are tapped through a
  quarter-wave section (95 / 95 / 72.6 Ω) plus a short 50 Ω line. Port 5 is the end of
  the ring.
- **Power split.** The tap impedances are chosen so that each tap takes 1/4, 1/3, 1/2 and
  then all of the power still on the ring, giving an equal split.
- **Loads.** Each port is loaded by its 94 Ω × 2.24 mm transformer and patch. The load is
  the patch's **active** impedance under sequential-rotation excitation, about 37 Ω
  (34–39 Ω), not 50 Ω.

<p align="center">
  <img src="../results/antenna/story/ring_feed_circuit.png" width="900"><br>
  <em>Figure 4. Equivalent circuit of the series-ring feed of one 2x2 sub-array (design v2b,
  24.125 GHz). Lines are labelled with characteristic impedance and electrical length; each
  90° ring section is ~81° of line plus the ~9° junction excess. Generated by
  <code>results/antenna/story/make_ring_circuit.py</code>.</em>
</p>

Port loads at 24.125 GHz, from the 4-port full-wave model of the coupled patches; each
includes the 94 Ω × 2.24 mm transformer:

| Port | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| Patch rotation and feed phase | 0° | −90° | −180° | −270° |
| Z_act (Ω) | 39.0 + j4.9 | 37.5 + j6.1 | 34.0 + j8.0 | 36.8 + j7.9 |

**How the circuit is used.**

- Each section is an ABCD matrix: Hammerstad–Jensen Z0 and εeff, plus conductor and
  dielectric loss. Cascading them gives S11 and the voltage at every port.
- Two of its inputs are measured in full wave rather than assumed:
  - the junction phase excess, from a 5-port openEMS model of the ring alone (port 1 plus
    ports 2–5);
  - the active port loads, from a 4-port openEMS model of the coupled patches.
- Once calibrated this way, the circuit was used to retune the ring in seconds instead of
  hours.
- The same cascade, extended to the central ring and the four sub-arrays, is the
  model behind the Monte Carlo yield and the loss breakdown (sections 6 and 8).

| 2x2 sub-array (full wave) | S11 at f0 | AR at f0 | AR < 3 dB band | Gain |
|---|---|---|---|---|
| Corporate feed | −12.5 dB | 2.06 dB | 23.63–24.20 GHz | 10.70 dBic |
| Series ring | −13.4 dB | 1.24 dB | 23.78–24.50 GHz | 10.82 dBic |
| Ring, tuned for active loads (final) | −14.5 dB | 0.87 dB | 23.75–24.35 GHz | 10.81 dBic |

The two layouts are compared in Fig. 5. The ring is more compact (shorter lines, less loss and spurious radiation) and its phase
progression is inherently sequential.

**How this relates to the literature.**

- The principle (SR of CP patches) is the classic one [1]–[3], [6].
- Ring- or loop-shaped "sequential-phase" feeds that tap four elements along one line
  have been published by Lin and Lin [5], with uniform-width lines extendable to
  2N x 2N, and by Li, Zhang and Feng [7], with a shorted loop feeding a 2x2 of
  corner-truncated patches.
- Evans, Gale and Sambell [4] showed for a 4x4 SR array that a series feed gives wider
  impedance and AR bandwidth than a corporate one, which matches my 2x2 comparison.
- My own contributions are:
  - the **two-level** arrangement (2x2 rings fed by a central ring);
  - **measuring and compensating the ring-junction phase excess** with a full-wave
    feed-only model;
  - designing the taps for the **active** patch impedance;
  - all of it at 24 GHz on a 0.168 mm laminate.

<p align="center">
  <img src="../results/antenna/feed/sr_subarray/layout_d7.50.png" width="380">
  <img src="../results/antenna/feed/sr_subarray/layout_ring_d7.50.png" width="380"><br>
  <em>Figure 5. 2x2 sub-array: corporate T-junction feed (left) vs series ring (right).</em>
</p>

### No sharp corners
Every bend of the feed is a curved arc (radius ~0.5 mm) instead of a mitred 90° corner.
At 24 GHz a corner on a 0.37 mm line radiates and adds parasitic reactance. Arcs keep
the SR phase error at ≤ 2.7° in the circuit model.

## 3. Method: full wave where it matters, calibrated circuits everywhere else

A 4x4 FDTD run takes ~3.5 h and ~16 GB on a laptop, so the design could not be tuned by
brute force. The workflow was:

1. **Element**: full-wave tuning of the single patch (4 runs).
2. **Feed alone**: the ring as a 5-port openEMS model. This measured the real power split
   and the tap phases (Fig. 6). Finding: each ring junction adds ~9° of electrical length, so the
   ring arcs were shortened by that amount.
3. **Patches alone**: the four patches of a 2x2 as a 4-port openEMS model. Mutual
   coupling is −17 to −25 dB, and the **active** impedance under SR excitation (~37 Ω)
   differs from the isolated one (~39 Ω). The ring was retuned for the active loads.
4. **Circuit model**: microstrip ABCD sections (Hammerstad–Jensen) loaded by those
   active impedances, recalibrated on steps 2–3. All feed tuning was done here, in
   milliseconds.
5. **Full-wave check** of every 2x2 iteration and of the final 4x4. The patch is 3.108 mm
   in the array vs 3.117 mm standalone, because coupling shifts the resonance.

<p align="center">
  <img src="../results/antenna/feed/ring_ports_zact2/split.png" width="420"><br>
  <em>Figure 6. Ring feed alone, full wave vs circuit model: power split and phase error of the
  four taps. The ±1 dB amplitude imbalance and the few-degree phase errors are the kind
  of error that sequential rotation absorbs.</em>
</p>

## 4. Design path: how the design got here

The final array is the result of about a dozen full-wave iterations. Each row below says
what changed, the key full-wave numbers, and what it taught me.

| # | Step | What changed | Full-wave result | Lesson |
|---|---|---|---|---|
| 1 | CP patch, probe fed | corner-truncated patch, L 3.124 mm, cut 0.30 mm, ideal probe | AR 0.36 dB, AR < 3 dB 24.05–24.20 GHz, S11 −12.9 dB, 6.6 dBic | the element works, but a probe needs a via in every patch |
| 2 | Edge feed | microstrip into the patch edge, no matching | Zin 129 + j74 Ω, S11 −5 dB | the radiating edge is high-impedance: a transformer is needed |
| 3 | + 94 Ω λ/4 transformer, 4 tuning runs | cut 0.33 → 0.27 mm, L 3.127 → 3.117 mm, transformer 2.45 → 2.24 mm | final: AR 0.13 dB, S11 −16.7 dB, 5.98 dBic | the cut sets the AR, L the centre frequency; on 0.168 mm the CP band is only ~150 MHz |
| 4 | T-junction alone, 3-port | 5 variants of the λ/4 stub (33–38 Ω) | best: S11 −29.9 dB, 0.13 dB insertion loss, balanced | building blocks validated before using them in an array |
| 5 | 2x2 SR, corporate feed | T-junctions + 90° delay lines [1]–[3] | S11 −12.5 dB, **AR 2.06 dB**, XPD 18.5 dB, 10.70 dBic | long delay lines → phase errors → poor AR |
| 6 | 2x2 SR, series ring | taps on a ring, a quarter guided wavelength apart [5], [7] | S11 −13.4 dB, **AR 1.24 dB**, XPD 23.0 dB, 10.82 dBic | ring adopted: more compact and wider band, as [4] found for series vs corporate feeds |
| 7 | Curved routing | 90° corners replaced by arcs | S11 −10.0 dB, AR 1.61 dB | field dumps showed the last patch on the ring starved (−9.7 dB instead of −6 dB): the ring had become electrically long |
| 8 | Ring feed alone, 5-port | measured split and tap phases of the ring | tap phase error grew −13 / −21 / −31° along the ring | every ring junction adds ~9–10°; ring arcs shortened (r 1.05 mm) → errors ≤ 3° |
| 9 | Shorter ring, patch L 3.108 mm | junction excess compensated, patch retuned in the array | S11 −11.3 dB, AR 0.87 dB, XPD 26.0 dB | AR fixed; matching still off |
| 10 | Patches alone, 4-port | coupled patches as a 4-port model | coupling −17 to −25 dB; active Z ≈ 37 Ω, not 50 Ω | the ring must be designed for the **active** loads |
| 11 | Taps re-solved for 37 Ω | new tap impedances | one 0.104 mm tap vanished in the feed-alone run (output −50 dB) | a mesh bug: narrow strips lost their mesh lines; fixed so strip edges always survive |
| 12 | **v2: circuit calibrated on the feed-alone run** | ring re-solved with the measured junction phase and active loads | **S11 −14.5 dB, AR 0.87 dB, XPD 26.0 dB, 10.81 dBic** | **sub-array frozen** |
| 13 | 4x4, two-level SR | four v2 sub-arrays on a central ring | first run lost: time-domain far-field dumps > 8 GB filled the disk | far field switched to frequency-domain dumps (tens of MB); disk watchdog added |
| 14 | **4x4 v2b** | same design, rerun safely | **S11 −19.1 dB, AR 0.12 dB, 16.0 dBic** | final design → yield and loss studies |

<p align="center">
  <img src="../results/antenna/story/design_evolution.png" width="900"><br>
  <em>Figure 7. Full-wave S11, axial ratio, cross-pol discrimination and gain of the six 2x2
  sub-array iterations (steps 5–12), generated by
  <code>results/antenna/story/make_evolution.py</code> from the runs' summary files.</em>
</p>

<p align="center">
  <img src="../results/antenna/subarray_2x2_ring_arcs/fields/J_24.125GHz.png" width="420"><br>
  <em>Figure 8. Surface current at 24.125 GHz on the curved-routing 2x2 (step 7): the field dumps
  show the imbalance between the patches that led to the ring-only and patch-only
  models.</em>
</p>

Fig. 7 tracks the 2x2 iterations; Fig. 8 is the current plot that exposed the imbalance at step 7.

What generalizes:

- **Model each block on its own before trusting the assembly.** Feed alone and patches
  alone each revealed an effect the full assembly only hinted at: the junction phase
  excess and the active impedance.
- **Calibrate the circuit on full wave, then tune in the circuit.** Seconds instead of
  hours per iteration, and the next full-wave run confirms it.
- **Check the tools as well as the design.** A mesh artefact and a disk-filling dump
  each cost a run.

## 5. Results of the final 4x4 (v2b)

<p align="center">
  <img src="../results/antenna/array_4x4_ring_v2b/s11_4x4.png" width="400">
  <img src="../results/antenna/array_4x4_ring_v2b/axial_ratio_4x4.png" width="400"><br>
  <img src="../results/antenna/array_4x4_ring_v2b/ff_E_plane.png" width="400">
  <img src="../results/antenna/array_4x4_ring_v2b/ff_H_plane.png" width="400"><br>
  <em>Figure 9. 4x4 full wave: S11, axial ratio, E-plane and H-plane realized gain (−3 dB marked).</em>
</p>

- **Matching** (Fig. 9): better than −17.6 dB across the band, and the −10 dB band is ~1.9 GHz
  wide. The two-level SR makes matching essentially a non-issue.
- **Polarization**: AR 0.12 dB at the centre and XPD 43.5 dB. AR < 3 dB covers
  23.43–24.78 GHz, more than five times the ISM band.
- **Gain**: 16.0 dBic peak with lossless copper. With 35 µm copper it is ~14.9 dBic at
  the centre and 14.6 dBic minimum over the chirp band.
  - The gain peak is at 24.18 GHz, about 50 MHz above the band centre.
  - Recentring would mean +7 µm of patch length. That buys only +0.1–0.3 dB and is
    below the etching tolerance, so the design was frozen as is.

## 6. Will the board that comes back from the fab work? (yield)

Details: [`results/antenna/yield/README.md`](../results/antenna/yield/README.md).

**Sensitivities.** Eight full-wave runs of the patch, one tolerance at a time. Shift of
the CP resonance per unit of each parameter:

| Parameter | Tolerance | Shift |
|---|---|---|
| Dk | ±0.05 | −3.25 GHz/unit |
| Thickness h | ±18 µm | −6.25 GHz/mm |
| Etching | ±20 µm | −6.9 GHz/mm |
| Real copper | — | −25 MHz and −0.3 dB |

**Monte Carlo on 10 000 boards** using the calibrated circuit model of the whole array:

- global Dk, h and etching per board (tolerance = 3σ);
- an independent ±2 µm (1σ) local variation on every patch and line;
- each board passes only if S11 < −10 dB, AR < 3 dB and gain ≥ spec at every frequency
  of the chirp band.

| Spec over 24.05–24.25 GHz | Yield |
|---|---|
| S11 < −10 dB | 100 % |
| AR < 3 dB | 99.9 % |
| Gain ≥ 13 dBic | **91 %** |
| Gain ≥ 14 dBic | 14 % |

Stress case (tolerance = 1σ, very pessimistic): 51 % at 13 dBic. Fig. 10 shows the yield
against the gain spec and the tornado of the individual tolerances.

<p align="center">
  <img src="../results/antenna/yield/mc_embedded_chirp/mc_yield_vs_gain_spec.png" width="400">
  <img src="../results/antenna/yield/mc_embedded_chirp/mc_tornado.png" width="400"><br>
  <em>Figure 10. Yield vs gain spec, and the tornado of the individual tolerances.</em>
</p>

Takeaways:

- Matching and polarization are robust, which is the payoff of two-level SR.
- Gain is the sensitive quantity. A thin, high-Q patch detunes and the gain peak moves
  out of the band, and **Dk is the dominant tolerance**.
- The 13 dBic spec is consistent with both the yield and the EIRP limit.

## 7. Link-budget consequence

With 13 dBic Tx and Rx and the BGT24LTR11 at full power with no attenuator:

- **EIRP** is ≈ 19 dBm, inside the 20 dBm limit.
- **Detection range** on a 0.01 m² drone at SNR 13 dB, noise figure 10–15 dB and
  3 dB system loss:

| Coherent integration | Range |
|---|---|
| 10 ms | 40–53 m |
| 100 ms | 70–94 m |

Because the EIRP limit binds only the transmitter, the natural next step for range is a
**larger receive array** (4x8 ≈ +2.5 dB, 8x8 ≈ +5 dB), not more Tx gain.

## 8. Where the gain goes, and what I would change

A gain budget at 24.125 GHz, anchored on the full-wave run, with the feed losses split
section by section by the circuit model:

| Item | dB |
|---|---|
| Aperture limit 4πA/λ² | 18.6 dBi |
| Directivity shortfall (coupling, finite ground, feed radiation) | −1.05 |
| Patch dielectric loss (thin, high-Q patch) | −1.02 |
| Feed lines, copper | −0.85 |
| Feed lines, dielectric | −0.50 |
| Patch copper | −0.30 |
| Mismatch + cross-pol | −0.06 |
| **Realized gain with copper** | **14.9 dBic** |

<p align="center">
  <img src="../results/antenna/feed/loss_breakdown_v2b/gain_budget.png" width="520">
  <img src="../results/antenna/feed/loss_breakdown_v2b/loss_breakdown.png" width="520"><br>
  <em>Figure 11. Gain budget, and feed loss by section at 24.05 / 24.15 / 24.25 GHz.</em>
</p>

The feed loses 1.35 dB in total (Fig. 11). Most of it is in the long 50 Ω lines: the 11.6 mm main
input (0.36 dB) and the central-ring branches (0.27 dB). The rings themselves cost less
than 0.1 dB each. If I did another iteration:

1. **Thicker or lower-loss laminate.** RO4350B at 0.254–0.338 mm, or RO3003. This would
   gain ~0.8–1 dB, give the patch a wider band and therefore a better yield. It means
   redesigning patch and feed.
2. **Put the transceiver right at the array input.** Up to +0.3 dB, at no design cost.
3. **Shorter or wider lines in the central ring**: +0.1–0.15 dB.

## 9. Limitations, stated plainly

- **Simulation only so far.** There is no VNA, so the design will be validated on the
  board by radar function (detection, range), not by measured S-parameters.
- **Tolerances.** Dk ±0.05 is the laminate spec. The thickness and etching tolerances,
  and the 2 µm local spread, are typical values that have not yet been confirmed with
  the fab.
- **The yield model** is a calibrated small-perturbation model at broadside. It is not
  a full-wave run of each board, so pattern and side-lobe changes are not covered.
- **Single-patch efficiency.** The FDTD efficiency of the single patch is unreliable,
  because the feed line crosses the far-field box. Gain and AR are unaffected; array
  numbers use the 4x4 run.

## Reproduce

```bash
# full-wave (openEMS) — single patch, 2x2, 4x4
python antenna/openems/edge_fed_patch_24ghz.py
python antenna/openems/sr_subarray_openems.py --feed ring
python antenna/openems/sr_subarray_openems.py --feed ring4x4 --L 3.108 --tag v2b
# tolerance sensitivity, Monte Carlo yield, loss breakdown
python antenna/openems/yield_patch_sensitivity.py
python antenna/yield/yield_montecarlo.py --prepare
python antenna/yield/yield_montecarlo.py --element embedded --band 24.05 24.25 --out-tag chirp
python antenna/yield/feed_loss_breakdown.py
```

## References

1. J. Huang, "A technique for an array to generate circular polarization with linearly
   polarized elements," *IEEE Trans. Antennas Propag.*, vol. AP-34, no. 9, pp. 1113–1124,
   Sep. 1986, doi:10.1109/TAP.1986.1143953.
2. P. S. Hall, J. S. Dahele, J. R. James, "Design principles of sequentially fed, wide
   bandwidth, circularly polarised microstrip antennas," *IEE Proc. H*, vol. 136, no. 5,
   pp. 381–389, Oct. 1989.
3. P. S. Hall, "Application of sequential feeding to wide bandwidth, circularly polarised
   microstrip patch arrays," *IEE Proc. H*, vol. 136, no. 5, pp. 390–398, Oct. 1989.
4. H. Evans, P. Gale, A. Sambell, "Performance of 4 x 4 sequentially rotated patch antenna
   array using series feed," *Electronics Letters*, vol. 39, no. 6, pp. 493–494, Mar. 2003,
   doi:10.1049/el:20030296.
5. S.-K. Lin, Y.-C. Lin, "A compact sequential-phase feed using uniform transmission lines
   for circularly polarized sequential-rotation arrays," *IEEE Trans. Antennas Propag.*,
   vol. 59, no. 7, pp. 2721–2724, Jul. 2011, doi:10.1109/TAP.2011.2152346.
6. U. R. Kraft, "An experimental study on 2x2 sequential-rotation arrays with circularly
   polarized microstrip radiators," *IEEE Trans. Antennas Propag.*, vol. 45, no. 10,
   pp. 1459–1466, Oct. 1997.
7. Y. Li, Z. Zhang, Z. Feng, "A sequential-phase feed using a circularly polarized shorted
   loop structure," *IEEE Trans. Antennas Propag.*, vol. 61, no. 3, pp. 1443–1447,
   Mar. 2013, doi:10.1109/TAP.2012.2227103.
8. A. B. Smolders, U. Johannsen, "Axial ratio enhancement for circularly-polarized
   millimeter-wave phased-arrays using a sequential rotation technique," *IEEE Trans.
   Antennas Propag.*, vol. 59, no. 9, pp. 3465–3469, Sep. 2011.
