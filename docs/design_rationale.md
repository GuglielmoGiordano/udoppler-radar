# Design rationale — what it does, the targets, and how they are met

This project is a **low-cost 24 GHz FMCW radar node that detects small drones at short
range and classifies them by the micro-Doppler signature of their rotors** — built
end-to-end, antenna included. It is a portfolio demonstrator of the full chain:
**antenna design → RF front-end → FMCW signal generation → micro-Doppler DSP → classification.**

## The application

Small quad / FPV drones are the defining low-cost air threat, and the hard part is not
seeing *something* move — it is telling a drone apart from a bird, a car, or wind-blown
clutter. The discriminator used across the industry is the **micro-Doppler of the spinning
rotors**: a symmetric fan of sidebands ("blade flash") around the body-Doppler line.

The commercial state of the art (e.g. Echodyne EchoGuard) detects a DJI-class drone at
~1 km, but costs tens of thousands and uses a beam-steering array. This node attacks the
other axis — **cost and buildability** — as a cheap, from-scratch sensor that reproduces
the same physics (range + rotor micro-Doppler) at a fraction of the price.

## Performance targets and how they are met

| Target | Value (goal) | How it is achieved |
|--------|--------------|--------------------|
| Target class | Group 1 (DJI Mavic/Phantom), FPV quads; σ ≈ 0.01 m² | design the link budget around a small RCS, not a large one |
| Detection range | ~100 m, stretch ~250 m | FMCW link budget: antenna gain (self-designed array) × coherent integration; honest for a low-power node |
| **Range measurement** | yes | **FMCW** — frequency ramp turns round-trip delay into a beat frequency (a plain CW/Doppler module gives no range) |
| Range resolution | ~0.6 m | **sweep bandwidth B = 250 MHz** (full 24.0–24.25 GHz ISM band): ΔR = c / 2B |
| Velocity resolution | ~0.1 m/s | coherent dwell: Δv = λ / (2·T_CPI), e.g. T_CPI ≈ 50 ms |
| **Rotor micro-Doppler** | sidebands to ±~10 kHz | **24 GHz carrier** (λ ≈ 12.4 mm): short wavelength opens the blade-flash band; captured at 48 kHz |
| Direction of motion | approaching vs receding | **I/Q down-conversion** (BGT24LTR11) — sign of the Doppler |
| Classification | drone vs bird | micro-Doppler features (sideband spacing/bandwidth) from the STFT pipeline |
| Field of view | fixed ~30–60° sector | the self-designed patch array's beamwidth (no scanning — see trade-off below) |
| Update rate | ~10–30 Hz | short chirp trains, streamed over USB |
| Cost (BOM) | ~€100–150 | BGT24LTR11 (~€8) + commodity MCU/PLL + RO4350B RF layer; **antenna is designed, not bought** |
| SWaP | small board, < 5 W, USB-powered | integrated 24 GHz transceiver + MCU, single PCB |

*Range numbers are order-of-magnitude design goals; the full link budget
(`docs/link_budget.md`) refines them.*

## Why these choices

- **FMCW over CW.** CW gives only velocity. FMCW adds range by sweeping the carrier and
  reading the beat frequency — the step from a "motion sensor" to a radar an operator can
  actually use.
- **24 GHz over lower bands.** Shorter wavelength means stronger micro-Doppler (wider rotor
  sidebands, better separability) and a physically small, high-gain antenna — a few cm.
- **Custom patch array over an off-the-shelf module.** The antenna is the engineering
  contribution: it is co-designed with the chip's RF feed in full-wave openEMS (FDTD), which is where the gain,
  beamwidth and Tx–Rx isolation (the CW/FMCW leakage bottleneck) are won or lost.
- **BGT24LTR11 transceiver.** Sold as a bare chip with published reference design data, so
  the radiating element can be *mine* on my own PCB — unlike a sealed module (CDM324) that
  cannot be opened.

## Honest positioning & limitations

This is deliberately **not** a 1 km, 360° air-defence radar — those buy range, wide
instantaneous coverage, and fast revisit with an expensive phased array. A low-cost node
must give one of those up:

> **Range × instantaneous field-of-view × low cost — pick two.**

This design picks **low cost + useful range in a sector**, and accepts a **fixed beam**
(no electronic scanning). Other honest caveats, kept visible rather than hidden:

- **Short range** (~hundreds of metres), driven by the small drone RCS and low transmit power.
- **Laminate loss at 24 GHz** — FR4 was rejected for the RF layer; even on RO4350B the thin
  substrate costs ~2.7 dB in feed and patch losses, budgeted explicitly in
  [antenna_design.md](antenna_design.md).
- **No VNA** — the antenna and matching are validated by EM simulation (openEMS) plus a Monte Carlo fabrication-yield study and by *radar
  function* (does it detect / range a target?), not by measured S-parameters.

The value of the project is the **complete, working chain built from scratch** — and
especially an antenna I designed, simulated and fabricated myself — not a range record.
