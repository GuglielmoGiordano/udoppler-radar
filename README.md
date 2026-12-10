# µDoppler-Radar — 24 GHz FMCW Drone Detection with a Self-Designed CP Patch-Array Front-End

A low-cost, end-to-end 24 GHz FMCW radar that detects small drones, measures their range
and speed, and recognises them by the **micro-Doppler signature of their rotor blades** —
built around **circularly polarized patch-array antennas I designed myself** on a Rogers
RO4350B RF layer, with an Infineon BGT24LTR11 transceiver mounted directly on the board.

> **Status:** work in progress. Antenna design and simulation are complete; the board
> (KiCad) is being routed; DSP runs on synthetic data. No hardware has been built yet.

> **Why this project:** small quad/FPV drones are the defining low-cost air threat, and the
> standard way to tell a drone apart from a bird or clutter is the micro-Doppler of its spinning
> rotors. This project reproduces that discriminator on a hobby budget — and, crucially, with an
> RF front-end whose antenna is a from-scratch design rather than an off-the-shelf module.

<p align="center">
  <img src="results/antenna/feed/layout_ring_4x4_d7.50.png" width="380">
  <img src="results/antenna/array_4x4_ring_v2b/ff_E_plane.png" width="420"><br>
  <em>Figure 1. The 4x4 LHCP array I designed (two-level sequential-rotation ring feed) and its simulated E-plane gain.</em>
</p>

---

## What this project demonstrates

| Area | Shown here |
|------|-----------|
| **Antenna design** | 24 GHz **LHCP 4×4 patch arrays** (Tx and Rx, one shared design) on RO4350B, two-level sequential-rotation ring feed, full-wave openEMS (FDTD) + calibrated circuit models, **Monte Carlo fabrication-yield analysis**, Tx–Rx coupling and chip-launch matching ([feed trade study](docs/feed_network_tradestudy.md)) |
| **RF system** | **requirements flow-down** from mission to every block; BGT24LTR11 + ADF4159 FMCW front-end with **I/Q**; full **link budget** |
| **Radar theory** | range/velocity resolution, radar equation, micro-Doppler of rotating scatterers |
| **DSP** | STFT spectrograms, rotor-blade sideband extraction, **drone-vs-bird** classification (Python) |
| **Methodology** | every number traced to a requirement; EM-simulation-driven, validated by *radar function* (no VNA / no spectrum analyzer) |

---

## How the design was derived

The architecture is **requirements-driven**: it starts from the mission and every hardware
number follows from it, with the equation and the value. The full chain is in
[`docs/requirements_flowdown.md`](docs/requirements_flowdown.md), computed by
[`system/`](system/) scripts.

| Mission need | Forces | Result |
|---|---|---|
| detect a DJI-class drone (σ = 0.01 m²) at **100 m** (200 m objective) | radar equation, EU limit **EIRP ≤ 20 dBm** | **Tx and Rx 4×4**, 13 dBic each after simulation and yield, no Tx pad, EIRP ≈ 19 dBm → **70–94 m** ([antenna design §7](docs/antenna_design.md#7-link-budget-consequence)); the pre-simulation budget assumed 17 dBi → 116 m ([link budget](docs/link_budget.md)). Larger Rx array for more range |
| range bin ≤ 1 m | ΔR = c/2B, EU band 24.05–24.25 GHz | **B = 200 MHz → 0.75 m** |
| see blade tips up to 155 m/s | ±25 kHz Doppler → 50 kHz chirp rate is impossible on an MCU | **two modes: FMCW for range + CW for micro-Doppler** |
| ADC and host link | 400 µs ramps, 2 MS/s I/Q → 51 Mbit/s | **USB 2.0 high-speed → STM32F723** |
| keep the receiver linear | IP1dB −28 dBm | **Tx–Rx isolation ≥ 40 dB** (antenna requirement) |
| near clutter vs micro-Doppler | different baseband bands per mode | **switched HPF**: 33 kHz (FMCW, R² compensation) / 20 Hz (CW) |

<p align="center">
  <img src="results/system/link_budget_margin.png" width="700"><br>
  <em>Figure 2. Link margin vs range.</em>
</p>

---

## System overview

<p align="center">
  <img src="docs/block_diagram.svg"><br>
  <em>Figure 3. System block diagram.</em>
</p>

The RF carrier never leaves the RF zone of the board. An ADF4159 PLL sweeps the
BGT24LTR11's VCO over 200 MHz (FMCW, range) or parks it (CW, rotor micro-Doppler); the
I/Q beat signal goes through a switched baseband filter into the STM32's ADCs and over
USB to Python on the host. Details: [`docs/architecture.md`](docs/architecture.md).

**System-level schematic** (reference designators, pins, nets):

<p align="center">
  <img src="docs/system_schematic.svg"><br>
  <em>Figure 4. System-level schematic (reference designators, pins, nets).</em>
</p>

---

## The antenna (core of the project)

**Full design story — choices, trade-offs, pictures and results: [`docs/antenna_design.md`](docs/antenna_design.md).**

| Parameter | Simulated result (openEMS full wave) |
|-----------|--------------------------------------|
| Band | 24.05–24.25 GHz (EU SRD; = BGT24LTR11 VCO range) |
| Element / array | corner-truncated edge-fed CP patch, 4×4, pitch 7.5 mm (0.60 λ0); Tx and Rx same design, opposite hand (Rx mirrored) |
| Feed | two-level **sequential rotation** [1]–[3], [6]: four 2×2 sub-arrays, each fed by a **series ring** with taps a quarter guided wavelength apart [4], [5], [7], driven by a central ring |
| Substrate | Rogers RO4350B 0.168 mm outer layers of a 4-layer RO4350B/FR4 hybrid (FR4 rejected for RF: ~10× the loss tangent at 24 GHz) |
| Polarization | LHCP, axial ratio 0.12 dB (< 3 dB over 23.43–24.78 GHz), XPD 43.5 dB |
| Matching | S11 < −17.6 dB over the band (−10 dB: 23.30–25.18 GHz) |
| Realized gain (co-pol, LHCP) | 16.0 dBic with ideal copper (dielectric loss included), ~14.9 dBic with real 35 µm copper; HPBW ≈ 21° |
| Fabrication yield | 91 % of boards ≥ 13 dBic over the chirp band (10 000-board Monte Carlo, [method](antenna/yield/)) |
| Tx–Rx isolation | 33 dB simulated on the board (target 40 dB: via fence / choke still to add) |
| Chip launch | two-section matching from the BGT24LTR11 pins: \|Γ\| < −19 dB, mismatch loss 0.05 dB |

Design flow: single patch → 2×2 sequential-rotation sub-array (corporate vs ring feed) →
feed and coupled patches as multi-port full-wave models → calibrated circuit model →
full-wave 4×4 → tolerance sensitivity and Monte Carlo yield → gain/loss budget →
Tx–Rx coupling on the board → chip-to-antenna launch.
Code in [`antenna/`](antenna/), results in [`results/antenna/`](results/antenna/) and
[`results/hardware/`](results/hardware/).

<p align="center">
  <img src="results/antenna/story/ring_feed_circuit.png" width="900"><br>
  <em>Figure 5. Equivalent circuit of the series-ring feed of one 2×2 sub-array (design v2b, 24.125 GHz):
  lines labelled with characteristic impedance and electrical length; port 1 = input,
  ports 2–5 = patches in ring order.</em>
</p>

**Why this feed.** Sequential rotation (each element rotated and fed 90° later than its
neighbour) cancels the residual axial ratio of the single CP patch and widens the CP and
matching bandwidth [1]–[3], [6], [8]. The series-ring version of the sequential-phase feed [5], [7]
was chosen over a corporate network with delay lines: in full wave it gave AR 1.24 dB vs 2.06 dB
on the 2×2, in a smaller footprint, in line with the series-vs-corporate comparison of [4].
Trade-offs and full comparison: [`docs/antenna_design.md`](docs/antenna_design.md) and
[`docs/feed_network_tradestudy.md`](docs/feed_network_tradestudy.md).

**Feed references**

1. J. Huang, "A technique for an array to generate circular polarization with linearly polarized elements," *IEEE Trans. Antennas Propag.*, vol. AP-34, no. 9, pp. 1113–1124, 1986, [doi:10.1109/TAP.1986.1143953](https://doi.org/10.1109/TAP.1986.1143953).
2. P. S. Hall, J. S. Dahele, J. R. James, "Design principles of sequentially fed, wide bandwidth, circularly polarised microstrip antennas," *IEE Proc. H*, vol. 136, no. 5, pp. 381–389, 1989.
3. P. S. Hall, "Application of sequential feeding to wide bandwidth, circularly polarised microstrip patch arrays," *IEE Proc. H*, vol. 136, no. 5, pp. 390–398, 1989.
4. H. Evans, P. Gale, A. Sambell, "Performance of 4 x 4 sequentially rotated patch antenna array using series feed," *Electron. Lett.*, vol. 39, no. 6, pp. 493–494, 2003, [doi:10.1049/el:20030296](https://doi.org/10.1049/el:20030296).
5. S.-K. Lin, Y.-C. Lin, "A compact sequential-phase feed using uniform transmission lines for circularly polarized sequential-rotation arrays," *IEEE Trans. Antennas Propag.*, vol. 59, no. 7, pp. 2721–2724, 2011, [doi:10.1109/TAP.2011.2152346](https://doi.org/10.1109/TAP.2011.2152346).
6. U. R. Kraft, "An experimental study on 2x2 sequential-rotation arrays with circularly polarized microstrip radiators," *IEEE Trans. Antennas Propag.*, vol. 45, no. 10, pp. 1459–1466, 1997.
7. Y. Li, Z. Zhang, Z. Feng, "A sequential-phase feed using a circularly polarized shorted loop structure," *IEEE Trans. Antennas Propag.*, vol. 61, no. 3, pp. 1443–1447, 2013, [doi:10.1109/TAP.2012.2227103](https://doi.org/10.1109/TAP.2012.2227103).
8. A. B. Smolders, U. Johannsen, "Axial ratio enhancement for circularly-polarized millimeter-wave phased-arrays using a sequential rotation technique," *IEEE Trans. Antennas Propag.*, vol. 59, no. 9, pp. 3465–3469, 2011.

---

## The board (in progress)

One 4-layer PCB (Multi-CB 4L-H01: RO4350B 0.168 mm outer layers on an FR4 core, 90.4 × 67.2 mm):
Rx array | BGT24LTR11 | Tx array along the top edge, PLL and I/Q baseband below, MCU, USB-C and
the LDOs on the back.

- **Stackup and line widths:** [`hardware/stackup/`](hardware/stackup/)
- **Floorplan and open decisions:** [`hardware/floorplan.md`](hardware/floorplan.md)
- **KiCad project** (schematic, layout, generator scripts): [`hardware/kicad/`](hardware/kicad/), schematic as
  [PDF](hardware/kicad/udoppler-radar-schematic.pdf)
- **Chip-to-antenna launch:** the BGT24LTR11 RF pins are not 50 Ω; a two-section matching line
  designed and verified in openEMS brings the chip's mismatch loss from 0.6 dB to 0.05 dB
  ([`results/hardware/chip_launch/`](results/hardware/chip_launch/))

<p align="center">
  <img src="results/hardware/floorplan_v0.png" width="800"><br>
  <em>Figure 6. Board floorplan: Rx array | BGT24LTR11 | Tx array on top, low-frequency electronics below.</em>
</p>

---

## Signal processing

Pipeline (in [`dsp/`](dsp/)):
1. Stream I/Q from the board over USB (FMCW: 2 MS/s during ramps; CW: 50 kS/s).
2. **FMCW frames:** range FFT → Doppler FFT per 32 ms CPI → non-coherent sum of 4 CPIs →
   CFAR detection (range, speed).
3. **CW dwell:** de-mean, Hann window, **STFT** → micro-Doppler spectrogram of the target.
4. Detect the body Doppler line + symmetric **rotor sidebands / blade flashes**.
5. Feature extraction (flash rate, sideband spacing/bandwidth) + track features →
   **drone vs. bird** decision.

*Today `dsp/` contains the CW micro-Doppler simulator and STFT (steps 3–4); the FMCW range
processing (step 2) is the next DSP deliverable.*

Runs on both **synthetic data** (a rotor-blade micro-Doppler model, no hardware needed) and, in
Phase 1, on **measured** captures.

---

## Results

<!-- TODO as each phase completes -->
- [x] Requirements flow-down, link budget and waveform sizing ([`results/system/`](results/system/))
- [x] Synthetic micro-Doppler spectrogram (model)
- [x] Single CP patch, full-wave (openEMS)
- [x] Simulated 4×4 CP array: S11, AR, pattern, gain, fabrication yield ([antenna design](docs/antenna_design.md))
- [x] Simulated Tx–Rx coupling on the board and chip-launch matching
- [ ] PCB layout complete (KiCad, in progress)
- [ ] Measured spectrogram of a real drone
- [ ] Drone-vs-bird classification accuracy

---

## Roadmap

- **Phase 0 — Design & simulation (no hardware):** requirements flow-down, link budget,
  patch arrays in openEMS, Python micro-Doppler DSP on synthetic data. *Fully reproducible today.*
- **Phase 1 — Custom board:** 4-layer RO4350B/FR4 hybrid PCB with BGT24LTR11 + ADF4159 + STM32F723,
  Tx 4×4 / Rx 4×4; bring-up; measured captures (calibrate rotor RCS).
- **Phase 1b (optional) — Rx 8×8:** +5 dB receive gain if the range margin is needed.
- **Phase 2 — Classification & packaging:** drone/bird classifier, modular enclosure, write-up.

---

## Repository structure

```
.
├── README.md
├── docs/
│   ├── requirements_flowdown.md   # mission → requirements → every design decision (start here)
│   ├── link_budget.md             # radar equation, SNR vs range, antenna sizing
│   ├── architecture.md            # block diagram, signal levels, modes, power budget
│   ├── block_diagram.svg
│   ├── antenna_design.md          # antenna design story, trade-offs, results
│   ├── feed_network_tradestudy.md # corporate vs sequential-rotation feeds
│   └── design_rationale.md        # positioning and trade-offs
├── system/                        # Python: params.py (all numbers, tagged), link_budget.py, waveform_design.py
├── antenna/                       # openEMS models (patch, feeds, 2×2, 4×4, Tx–Rx coupling), yield and loss analysis
├── hardware/                      # stackup, floorplan, KiCad schematic + layout generator and board
├── dsp/                           # micro-Doppler simulator + STFT
│   ├── microdoppler_sim.py
│   └── spectrogram.py
└── results/                       # plots (results/system/: link budget and waveform)
```

Reproduce the system plots: `pip install -r requirements.txt`, then
`python system/link_budget.py` and `python system/waveform_design.py`.

---

## Skills demonstrated

`Antenna design (openEMS / FDTD)` · `CP microstrip arrays` · `Tolerance & yield analysis` · `24 GHz / K-band RF` · `Radar link budget` · `Requirements flow-down` ·
`FMCW / CW Doppler` · `Micro-Doppler DSP` · `Python (NumPy/SciPy)` · `PCB design (KiCad)` ·
`Measurement-light validation methodology`

## References

- Infineon XENSIV BGT24LTR11 / BGT24MTR12 datasheets & reference antenna designs
- V. C. Chen, *The Micro-Doppler Effect in Radar* (rotor signatures)
- MIT Lincoln Lab IAP "Build a Small Radar System" (Charvat) — DSP/architecture reference

---

*Author: Guglielmo Giordano — M.Sc. Communications & Electronic Engineering (Antenna Engineering), TUM.*
<!-- TODO: add LinkedIn / contact line if you want recruiters to reach you -->
