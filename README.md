# µDoppler-Radar — 24 GHz Drone Detection with a Custom CP Patch-Array Front-End

A low-cost, end-to-end 24 GHz radar that detects small drones and classifies them by the
**micro-Doppler signature of their rotor blades** — built around a **circularly polarized patch-array antenna I
designed myself** (RO4350B), with an Infineon XENSIV BGT24 transceiver mounted directly on the board.

> **Why this project:** small quad/FPV drones are the defining low-cost air threat, and the
> standard way to tell a drone apart from a bird or clutter is the micro-Doppler of its spinning
> rotors. This project reproduces that discriminator on a hobby budget — and, crucially, with an
> RF front-end whose antenna is a from-scratch design rather than an off-the-shelf module.

<p align="center">
  <img src="results/antenna/feed/layout_ring_4x4_d7.50.png" width="380">
  <img src="results/antenna/array_4x4_ring_v2b/ff_E_plane.png" width="420"><br>
  <em>The 4x4 LHCP array I designed (two-level sequential-rotation ring feed) and its simulated E-plane gain.</em>
</p>

---

## What this project demonstrates

| Area | Shown here |
|------|-----------|
| **Antenna design** | 24 GHz **LHCP 4x4 patch array** on RO4350B, two-level sequential-rotation ring feed, full-wave openEMS (FDTD) + calibrated circuit models, **Monte Carlo fabrication-yield analysis** |
| **RF system** | BGT24-based front-end on a custom PCB; CW/Doppler with **I/Q**, FMCW-ready via external PLL; full **link budget** |
| **Radar theory** | range/velocity resolution, radar equation, micro-Doppler of rotating scatterers |
| **DSP** | STFT spectrograms, rotor-blade sideband extraction, **drone-vs-bird** classification (Python) |
| **Methodology** | EM-simulation-driven design validated by *radar function* (no VNA / no spectrum analyzer) |

---

## System overview

```
 Drone ──▶ Tx patch array ──▶            BGT24 (SMT on PCB)            ──▶ IF ──▶ ADC ──▶ DSP ──▶ class.
            Rx patch array ──▶  oscillator + I/Q mixer (24.125 GHz)
```

<!-- TODO: replace with docs/block_diagram.png (already drafted) -->

The RF carrier never leaves the board: the BGT24 mixer brings the Doppler return down to
**audio-rate baseband**, so the entire signal-processing chain runs as an FFT/STFT on a
sound-card ADC. See [`docs/link_budget.md`](docs/link_budget.md) for the detection-range analysis.

---

## The antenna (core of the project)

**Full design story — choices, trade-offs, pictures and results: [`docs/antenna_design.md`](docs/antenna_design.md).**

| Parameter | Simulated result (openEMS full wave) |
|-----------|--------------------------------------|
| Band | 24.05–24.25 GHz (ISM / SRD) |
| Element / array | corner-truncated edge-fed CP patch, 4x4, pitch 7.5 mm (0.60 λ0) |
| Substrate | Rogers RO4350B, 0.168 mm (FR4 rejected: ~10x the loss tangent at 24 GHz) |
| Polarization | LHCP, axial ratio 0.12 dB (< 3 dB over 23.43–24.78 GHz), XPD 43.5 dB |
| Matching | S11 < −17.6 dB over the band (−10 dB: 23.30–25.18 GHz) |
| Realized gain | 16.0 dBic lossless, ~14.9 dBic with 35 µm copper; HPBW ≈ 21–22° |
| Fabrication yield | 91 % of boards ≥ 13 dBic over the chirp band (10 000-board Monte Carlo) |

Design flow: single patch → 2x2 sequential-rotation sub-array (corporate vs ring feed) →
feed and coupled patches as multi-port full-wave models → calibrated circuit model →
full-wave 4x4 → tolerance sensitivity and Monte Carlo yield → gain/loss budget.
Code in [`antenna/`](antenna/), results in [`results/antenna/`](results/antenna/).

---

## Signal processing

Pipeline (in [`dsp/`](dsp/)):
1. Capture I/Q baseband from the sound-card ADC (48 kHz).
2. De-mean, Hann window, **STFT** → micro-Doppler spectrogram.
3. Detect the central (body) Doppler line + symmetric **rotor sidebands**.
4. Feature extraction (sideband spacing/bandwidth) → **drone vs. bird** decision.

Runs on both **synthetic data** (a rotor-blade micro-Doppler model, no hardware needed) and, in
Phase 1, on **measured** captures.

---

## Results

<!-- TODO as each phase completes -->
- [x] Simulated 4x4 CP array: S11, AR, pattern, gain, fabrication yield ([antenna design](docs/antenna_design.md))
- [ ] Synthetic micro-Doppler spectrogram (model)
- [ ] Measured spectrogram of a real drone
- [ ] Drone-vs-bird classification accuracy

---

## Roadmap

- **Phase 0 — Design & simulation (no hardware):** patch array in openEMS (FDTD), link budget, Python
  micro-Doppler DSP on synthetic data. *Fully reproducible today.*
- **Phase 1 — Custom board:** RO4350B RF PCB with BGT24 + the designed array; bring-up; measured captures.
- **Phase 2 — Classification & packaging:** drone/bird classifier, modular enclosure, write-up.

---

## Repository structure

```
.
├── README.md
├── docs/            # block diagram, system notes, link budget, the build-guide PDF
│   ├── block_diagram.svg
│   ├── antenna_design.md   # antenna design story, trade-offs, results
│   └── link_budget.md
├── antenna/         # openEMS models (patch, feeds, 2x2, 4x4), yield and loss analysis
├── hardware/        # KiCad schematic/layout of the BGT24 + patch board (Phase 1)
├── dsp/             # Python: acquisition, STFT micro-Doppler, classification
│   ├── microdoppler_sim.py
│   └── spectrogram.py
└── results/         # plots, measured captures
```

---

## Skills demonstrated

`Antenna design (openEMS / FDTD)` · `CP microstrip arrays` · `Tolerance & yield analysis` · `24 GHz / K-band RF` · `Radar link budget` ·
`FMCW / CW Doppler` · `Micro-Doppler DSP` · `Python (NumPy/SciPy)` · `PCB design (KiCad)` ·
`Measurement-light validation methodology`

## References

- Infineon XENSIV BGT24LTR11 / BGT24MTR12 datasheets & reference antenna designs
- V. C. Chen, *The Micro-Doppler Effect in Radar* (rotor signatures)
- MIT Lincoln Lab IAP "Build a Small Radar System" (Charvat) — DSP/architecture reference

---

*Author: Guglielmo Giordano — M.Sc. Communications & Electronic Engineering (Antenna Engineering), TUM.*
<!-- TODO: add LinkedIn / contact line if you want recruiters to reach you -->
