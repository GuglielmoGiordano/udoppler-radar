# µDoppler-Radar — 24 GHz FMCW Drone Detection with a Self-Designed Patch-Array Front-End

A low-cost, end-to-end 24 GHz FMCW radar that detects small drones, measures their range
and speed, and recognises them by the **micro-Doppler signature of their rotor blades** —
built around **patch-array antennas I designed myself** on a Rogers RO4350B RF layer, with
an Infineon BGT24LTR11 transceiver mounted directly on the board.

> **Why this project:** small quad/FPV drones are the defining low-cost air threat, and the
> standard way to tell a drone apart from a bird or clutter is the micro-Doppler of its spinning
> rotors. This project reproduces that discriminator on a hobby budget — and, crucially, with an
> RF front-end whose antenna is a from-scratch design rather than an off-the-shelf module.

<!-- TODO: add a hero image — the measured micro-Doppler spectrogram or the antenna layout -->

---

## What this project demonstrates

| Area | Shown here |
|------|-----------|
| **Antenna design** | 24 GHz microstrip **patch arrays** (Tx and Rx 4×4, one shared design) on RO4350B, corporate feed with **sequential rotation** for CP ([feed trade study](docs/feed_network_tradestudy.md)), full-wave simulation (openEMS) |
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
| detect a DJI-class drone (σ = 0.01 m²) at **100 m** (200 m objective) | radar equation, EU limit **EIRP ≤ 20 dBm** | **Tx and Rx 4×4 (17 dBi)**, Tx behind a 3.5 dB pad to stay at EIRP 19.6 dBm → **116 m** (8×8 Rx upgrade: 155 m) ([link budget](docs/link_budget.md)) |
| range bin ≤ 1 m | ΔR = c/2B, EU band 24.05–24.25 GHz | **B = 200 MHz → 0.75 m** |
| see blade tips up to 155 m/s | ±25 kHz Doppler → 50 kHz chirp rate is impossible on an MCU | **two modes: FMCW for range + CW for micro-Doppler** |
| ADC and host link | 400 µs ramps, 2 MS/s I/Q → 51 Mbit/s | **USB 2.0 high-speed → STM32F723** |
| keep the receiver linear | IP1dB −28 dBm | **Tx–Rx isolation ≥ 40 dB** (antenna requirement) |
| near clutter vs micro-Doppler | different baseband bands per mode | **switched HPF**: 33 kHz (FMCW, R² compensation) / 20 Hz (CW) |

![Link margin vs range](results/system/link_budget_margin.png)

---

## System overview

![System block diagram](docs/block_diagram.svg)

The RF carrier never leaves the RF zone of the board. An ADF4159 PLL sweeps the
BGT24LTR11's VCO over 200 MHz (FMCW, range) or parks it (CW, rotor micro-Doppler); the
I/Q beat signal goes through a switched baseband filter into the STM32's ADCs and over
USB to Python on the host. Details: [`docs/architecture.md`](docs/architecture.md).

**System-level schematic** (reference designators, pins, nets):

![System-level schematic](docs/system_schematic.svg)

---

## The antenna (core of the project)

| Parameter | Target |
|-----------|--------|
| Band | 24.05–24.25 GHz (EU SRD; = BGT24LTR11 VCO range) |
| Substrate | Rogers RO4350B 0.168 mm RF zone on an FR4 hybrid board |
| Apertures | separate Tx and Rx, both **4×4** (same design); Rx 8×8 as range upgrade |
| Gain | ≈ 17 dBi realized each; Tx behind a 3.5 dB pad (EU EIRP ≤ 20 dBm) ([why](docs/requirements_flowdown.md#3--link-budget--antennas-tx-power-noise-figure-integration-time)) |
| Tx–Rx isolation | **≥ 40 dB** (keeps the receiver 10 dB below compression) |
| Polarisation | circular, Tx and Rx of opposite hand (receives the body's odd-bounce echo) |

Design flow: single patch → array factor → feed network → full-wave simulation
(openEMS, FDTD) → Tx/Rx isolation → tolerance and FR4-vs-Rogers loss study. Models and
results live in [`antenna/`](antenna/).

**Why not FR4 for the antenna:** at 24 GHz FR4 (tanδ ≈ 0.02) would cost several dB of feed
loss in a corporate network, a large part of the array gain; the RF zone is
RO4350B (tanδ ≈ 0.0037) and the rest of the board is FR4. The quantified study is a
planned deliverable.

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
- [ ] Single CP patch, full-wave (openEMS)
- [ ] Simulated patch-array pattern, gain and Tx–Rx isolation
- [ ] Measured spectrogram of a real drone
- [ ] Drone-vs-bird classification accuracy

---

## Roadmap

- **Phase 0 — Design & simulation (no hardware):** requirements flow-down, link budget,
  patch arrays in openEMS, Python micro-Doppler DSP on synthetic data. *Fully reproducible today.*
- **Phase 1 — Custom board:** RO4350B/FR4 hybrid PCB with BGT24LTR11 + ADF4159 + STM32F723,
  Tx 4×4 / Rx 4×4; bring-up; set the Tx pad from measured power; measured captures
  (calibrate rotor RCS).
- **Phase 1b (optional) — Rx 8×8:** +5 dB, range 116 → 155 m, if the margin is needed.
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
│   └── design_rationale.md        # positioning and trade-offs
├── system/                        # Python: params.py (all numbers, tagged), link_budget.py, waveform_design.py
├── antenna/                       # patch-array design, openEMS models
├── hardware/                      # BOM (KiCad schematic/layout in Phase 1)
├── dsp/                           # micro-Doppler simulator + STFT
│   ├── microdoppler_sim.py
│   └── spectrogram.py
└── results/                       # plots (results/system/: link budget and waveform)
```

Reproduce the system plots: `pip install -r requirements.txt`, then
`python system/link_budget.py` and `python system/waveform_design.py`.

---

## Skills demonstrated

`Antenna design (openEMS / CST)` · `Microstrip arrays` · `24 GHz / K-band RF` · `Radar link budget` · `Requirements flow-down` ·
`FMCW / CW Doppler` · `Micro-Doppler DSP` · `Python (NumPy/SciPy)` · `PCB design (KiCad)` ·
`Measurement-light validation methodology`

## References

- Infineon XENSIV BGT24LTR11 / BGT24MTR12 datasheets & reference antenna designs
- V. C. Chen, *The Micro-Doppler Effect in Radar* (rotor signatures)
- MIT Lincoln Lab IAP "Build a Small Radar System" (Charvat) — DSP/architecture reference

---

*Author: Guglielmo Giordano — M.Sc. Communications & Electronic Engineering (Antenna Engineering), TUM.*
<!-- TODO: add LinkedIn / contact line if you want recruiters to reach you -->
