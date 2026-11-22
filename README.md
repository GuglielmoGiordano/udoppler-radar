# µDoppler-Radar — 24 GHz Drone Detection with a Custom FR4 Patch-Array Front-End

A low-cost, end-to-end 24 GHz radar that detects small drones and classifies them by the
**micro-Doppler signature of their rotor blades** — built around a **patch-array antenna I
designed myself** on FR4, with an Infineon XENSIV BGT24 transceiver mounted directly on the board.

> **Why this project:** small quad/FPV drones are the defining low-cost air threat, and the
> standard way to tell a drone apart from a bird or clutter is the micro-Doppler of its spinning
> rotors. This project reproduces that discriminator on a hobby budget — and, crucially, with an
> RF front-end whose antenna is a from-scratch design rather than an off-the-shelf module.

<!-- TODO: add a hero image — the measured micro-Doppler spectrogram or the antenna layout -->

---

## What this project demonstrates

| Area | Shown here |
|------|-----------|
| **Antenna design** | 24 GHz microstrip **patch array on FR4**, series/corporate feed, matching, simulated pattern & gain (CST) |
| **RF system** | BGT24-based front-end on a custom PCB; CW/Doppler with **I/Q**, FMCW-ready via external PLL; full **link budget** |
| **Radar theory** | range/velocity resolution, radar equation, micro-Doppler of rotating scatterers |
| **DSP** | STFT spectrograms, rotor-blade sideband extraction, **drone-vs-bird** classification (Python) |
| **Methodology** | EM-simulation-driven design validated by *radar function* (no VNA / no spectrum analyzer) |

---

## System overview

```
 Drone ──▶ Tx patch array ──▶            BGT24 (SMT on FR4)           ──▶ IF ──▶ ADC ──▶ DSP ──▶ class.
            Rx patch array ──▶  oscillator + I/Q mixer (24.125 GHz)
```

<!-- TODO: replace with docs/block_diagram.png (already drafted) -->

The RF carrier never leaves the board: the BGT24 mixer brings the Doppler return down to
**audio-rate baseband**, so the entire signal-processing chain runs as an FFT/STFT on a
sound-card ADC. See [`docs/link_budget.md`](docs/link_budget.md) for the detection-range analysis.

---

## The antenna (core of the project)

| Parameter | Target |
|-----------|--------|
| Center frequency | 24.125 GHz (ISM) |
| Substrate | FR4 (cost-driven) — loss budgeted explicitly |
| Elements | N×M microstrip patch array (Tx + separate Rx aperture) |
| Gain (per aperture) | ~15–20 dBi (design goal) |
| Tx–Rx isolation | maximized (separate apertures + guard) — the CW bottleneck |

Design flow: single patch → array factor → feed network → full-wave CST → tolerance/FR4-loss study.
All CST models, results and the design report live in [`antenna/`](antenna/).

**FR4 at 24 GHz is lossy** — that trade-off (cost vs. feed loss) is analyzed in
[`antenna/fr4_loss_study.md`](antenna/fr4_loss_study.md), with a Rogers-coupon hybrid as a fallback.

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
- [ ] Simulated patch-array pattern & gain (CST)
- [ ] Synthetic micro-Doppler spectrogram (model)
- [ ] Measured spectrogram of a real drone
- [ ] Drone-vs-bird classification accuracy

---

## Roadmap

- **Phase 0 — Design & simulation (no hardware):** patch array in CST, link budget, Python
  micro-Doppler DSP on synthetic data. *Fully reproducible today.*
- **Phase 1 — Custom board:** FR4 PCB with BGT24 + the designed array; bring-up; measured captures.
- **Phase 2 — Classification & packaging:** drone/bird classifier, modular enclosure, write-up.

---

## Repository structure

```
.
├── README.md
├── docs/            # block diagram, system notes, link budget, the build-guide PDF
│   ├── block_diagram.svg
│   └── link_budget.md
├── antenna/         # CST models, patch-array design report, FR4 loss study
├── hardware/        # KiCad schematic/layout of the BGT24 + patch board (Phase 1)
├── dsp/             # Python: acquisition, STFT micro-Doppler, classification
│   ├── microdoppler_sim.py
│   └── spectrogram.py
└── results/         # plots, measured captures
```

---

## Skills demonstrated

`Antenna design (CST)` · `Microstrip arrays` · `24 GHz / K-band RF` · `Radar link budget` ·
`FMCW / CW Doppler` · `Micro-Doppler DSP` · `Python (NumPy/SciPy)` · `PCB design (KiCad)` ·
`Measurement-light validation methodology`

## References

- Infineon XENSIV BGT24LTR11 / BGT24MTR12 datasheets & reference antenna designs
- V. C. Chen, *The Micro-Doppler Effect in Radar* (rotor signatures)
- MIT Lincoln Lab IAP "Build a Small Radar System" (Charvat) — DSP/architecture reference

---

*Author: Guglielmo Giordano — M.Sc. Communications & Electronic Engineering (Antenna Engineering), TUM.*
<!-- TODO: add LinkedIn / contact line if you want recruiters to reach you -->
