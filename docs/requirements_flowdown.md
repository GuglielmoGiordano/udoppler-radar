# Requirements flow-down: from "detect a drone at 100–200 m" to every block

This document is the spine of the project. It starts from the mission, and every
hardware number (antenna gain, Tx power, noise figure, bandwidth, chirp, ADC rate, USB,
filters) is **derived** from it, with the equation and the value. Each decision has an
ID (`D-x`) and names the requirement (`R-x`) or constraint (`C-x`) that forces it, so
any choice can be traced back up the chain.

The numbers are produced by two scripts, so they stay consistent:
[`system/link_budget.py`](../system/link_budget.py) and
[`system/waveform_design.py`](../system/waveform_design.py), both reading
[`system/params.py`](../system/params.py). Details of the radar equation are in
[`link_budget.md`](link_budget.md); the resulting hardware is in
[`architecture.md`](architecture.md).

```mermaid
flowchart TD
    M["Mission<br/>detect and classify DJI-class drones<br/>at 100 m (threshold) to 200 m (objective)"]
    M --> R1["R-1 target σ = 0.01 m²"]
    M --> R2["R-2 range 100 / 200 m<br/>Pd 0.9, Pfa 1e-6"]
    M --> R3["R-3 range bin ≤ 1 m"]
    M --> R45["R-4 body ≤ 20 m/s<br/>R-5 blade tips ≤ 155 m/s"]
    M --> R6["R-6 update ≥ 4 Hz"]
    C1["C-1 EU: 24.05–24.25 GHz<br/>EIRP ≤ 20 dBm"] --> D3
    C2["C-2 BGT24LTR11: Pt 6 dBm<br/>NF 10 dB, IP1dB −28 dBm"] --> LB
    R1 --> LB["Link budget"]
    R2 --> LB
    LB --> D3["D-3 Tx 4×4, 17 dBi<br/>+ 3.5 dB back-off"]
    LB --> D4["D-4 Rx 4×4, 17 dBi<br/>(8×8 upgrade)"]
    LB --> D7["D-7 CPI 32 ms × 4"]
    R3 --> D1["D-1 B = 200 MHz → 0.75 m"]
    C1 --> D1
    R45 --> D5["D-5 two modes:<br/>FMCW (range) + CW (rotors)"]
    D5 --> D6["D-6 400 µs ramp, 2 kHz PRF"]
    D6 --> D8["D-8 ADC 2 MS/s I/Q"]
    D8 --> D9["D-9 USB high-speed<br/>→ STM32F723"]
    R6 --> D7
    D5 --> D10["D-10 switched HPF"]
    C2 --> D12["D-12 Tx–Rx isolation ≥ 40 dB"]
    D3 --> D12
```

---

## 1 · Mission and top-level requirements

> **Mission.** A low-cost, USB-powered sensor that detects a small multirotor drone in a
> fixed sector, measures its range and radial speed, and recognises it as a drone (not a
> bird or clutter) from the micro-Doppler of its rotors.

| ID | Requirement | Value | Rationale |
|---|---|---|---|
| R-1 | Target | DJI Mavic/Phantom class, body RCS **σ = 0.01 m² (−20 dBsm)** at 24 GHz | conservative end of published K-band values |
| R-2 | Detection range | **100 m threshold**, 200 m objective; $P_d$ = 0.9, $P_{fa}$ = 10⁻⁶ | useful warning time for a drone at 10–15 m/s |
| R-3 | Range resolution | range bin **≤ 1 m** | separate a drone from a nearby tree/pole, two drones |
| R-4 | Radial velocity | up to **±20 m/s**, sign resolved | DJI sport mode ~20 m/s |
| R-5 | Micro-Doppler | blade tips up to **155 m/s** (DJI ~85 m/s, 5″ FPV props ~155 m/s) | classification feature |
| R-6 | Update rate | **≥ 4 Hz** | track a 20 m/s target with ≤ 5 m between updates |
| R-7 | Field of view | fixed sector, **≥ 10°** (no scanning) | cost; see D-4 |
| R-8 | Power / interface | USB 2.0 bus-powered, **< 2.5 W**, one cable | portable demonstrator |
| R-9 | Cost | BOM **€100–150** | hobby budget |

## 2 · Constraints that are not ours to choose

| ID | Constraint | Value | Source |
|---|---|---|---|
| C-1 | EU frequency band and power | **24.05–24.25 GHz, EIRP ≤ 20 dBm (100 mW)** | ERC/REC 70-03 (SRD / radiodetermination); verify the current BNetzA text |
| C-2 | Transceiver | BGT24LTR11: $P_t$ 2/**6**/10 dBm, NF **10 dB** SSB (max 18), conversion gain 20 dB, IP1dB −28 dBm, VCO 24.05–24.25 GHz, ÷16 divider output, 50 Ω RF ports, 1 kΩ IF | Infineon datasheet V1.33 (2026-10-07) |
| C-3 | No VNA, no spectrum analyser | validate by EM simulation and by radar function | lab constraint |
| C-4 | Host link | USB 2.0 (full-speed ≈ 8 Mbit/s or high-speed ≈ 240 Mbit/s practical) | |

## 3 · Link budget → antennas, Tx power, noise figure, integration time

Full derivation: [link_budget.md](link_budget.md). The chain:

**D-2 · Tx power is the chip's +6 dBm, backed off by 3.5 dB.** No PA: the BGT24LTR11
already exceeds the EIRP limit with a 4×4 antenna (below), so a PA would only add cost
and heat.

**D-3 · Tx antenna = 4×4 array (17.1 dBi), with a Tx back-off pad.** Tx and Rx use the
**same 4×4 array design**, so only one array, feed and transition has to be designed and
verified in openEMS. From C-1, $P_t + G_t \le 20$ dBm; with $G_t$ = 17.1 dBi the chip's
+6 dBm gives 23.1 dBm, so the Tx feed carries a **3.5 dB attenuator → EIRP 19.6 dBm**.
The pad value is set at bring-up from the measured $P_t$ (datasheet spread 2–10 dBm,
O-2). At a capped EIRP, Tx gain does not buy range by itself; what the 4×4 Tx buys over a
smaller Tx array is using the *whole* EIRP allowance (+1.7 dB over a 2×2 at full power),
a Tx beam matched to the Rx beam (less clutter illuminated outside the field of view) and
a single array design.

**D-4 · Rx antenna = 4×4 array (17.1 dBi); 8×8 is the upgrade path.** With EIRP fixed,
the remaining SNR must come from $G_r$ and $T_{CPI}$. Inverting the radar equation gives
the Rx gain needed per range:

![Required Rx gain vs range](../results/system/required_rx_gain.png)

| Rx array | realized gain | beam (HPBW) | body detection range (σ = 0.01 m²) |
|---|---|---|---|
| **4×4, 30 mm (baseline)** | 17.1 dBi | 21° | **116 m** → meets the threshold with +2.6 dB margin at 100 m |
| 8×8, 60 mm (upgrade) | 22.1 dBi | 11° | 155 m → +7.6 dB margin at 100 m |
| 16×16, 120 mm | 27.1 dBi | 5° | 207 m → reaches 200 m, but beam too narrow for R-7 |

So **R-2 threshold (100 m) is met with the 4×4 pair; R-2 objective (200 m) is met only
for larger drones** (σ ≈ 0.03 m²: 155 m with 4×4, 206 m with an 8×8 Rx). The 2.6 dB
margin at 100 m is thin (no fluctuation loss included), so the 8×8 Rx stays as a
documented upgrade that needs no other change to the system. The 21° beam (37 m wide at
100 m) sets the field of view (R-7).

**D-7 · CPI = 32 ms, 4 CPIs per detection.** $T_{CPI}$ is capped by range migration:
a 20 m/s drone moves 0.64 m in 32 ms, just under one range bin. Four CPIs are added
non-coherently (required SNR drops from 13.1 to 8.0 dB per CPI). That fills 128 ms of
the 250 ms frame (R-6).

**Noise figure.** The chip NF (10 dB typ) is fixed; the baseband must not add more than
~1 dB, which sets the op-amp noise (< ~10 nV/√Hz against the 16 nV/√Hz IF noise).

**Rotor visibility (classification).** Bracketed between 12 m (pessimistic) and 78 m
(blade-flash model) with the 4×4 pair; this is the main risk, to be settled by measurement
(O-1). Detection does not depend on it.

## 4 · Range resolution → sweep bandwidth

**D-1 · B = 200 MHz, the whole legal band.** $\Delta R = c/2B$: R-3 (≤ 1 m) needs
$B \ge 150$ MHz; C-1 allows 200 MHz (24.05–24.25 GHz, which is also exactly the
BGT24LTR11 VCO range) → **ΔR = 0.75 m**. *(Earlier docs said 250 MHz / 0.6 m; the
24.00–24.05 GHz slice is outside the chip's VCO range.)*

## 5 · Waveform and timing

![Ramp-time trade](../results/system/waveform_design_space.png)

**D-5 · Two interleaved modes: FMCW for range, CW for micro-Doppler.** To see blade tips
at 155 m/s (R-5) the slow-time sample rate must cover $2 v_{tip}/\lambda = \pm 25$ kHz,
i.e. a **50 kHz chirp rate** if done in FMCW. With 200 MHz in a 16 µs ramp and 240 m
range, the beat reaches 20 MHz → **50 MS/s ADCs and > 1 Gbit/s** to the host. Not
possible with an MCU and USB. Instead the frame alternates:

* **FMCW** (range, detection): slow enough for the ADC and USB.
* **CW** (carrier parked by the PLL): the I/Q output *is* the Doppler signal, so
  50 kS/s complex covers ±25 kHz unambiguously. CW has no range, but the FMCW part
  already says where the drone is. *(This replaces the earlier ~22 k chirps/s plan,
  which conflicted with the PLL, the ADC and USB.)*

**D-6 · FMCW chirp: 400 µs ramp + 100 µs reset (PRF 2 kHz).** Chain:
ADC rate $f_s$ = 2 MS/s (D-8) → max beat $0.4 f_s$ = 800 kHz → with $R_{max}$ = 240 m,
slope $S = f_b c / 2R$ = 0.5 MHz/µs → ramp $B/S$ = **400 µs**, 800 samples/chirp,
3.33 kHz of beat per metre. Consequences, accepted:

* FMCW velocity is ambiguous beyond ±6.2 m/s → de-aliased with the CW-mode Doppler and
  the tracker;
* range–Doppler coupling ≤ 0.97 m at 20 m/s (≈ 1 bin) → corrected with the CW Doppler.

![One frame](../results/system/frame_timing.png)

**Frame (R-6):** 4 × 32 ms FMCW + 122 ms CW = **250 ms → 4.0 Hz**.

## 6 · ADC and USB → MCU

**D-8 · ADC: 2 MS/s complex (I and Q sampled simultaneously), 12 bit.** Set by the
ramp trade above; CW mode reuses the same rate and decimates ÷40 to 50 kS/s on the MCU
(an analog anti-alias filter per mode is not needed). 12 bit is enough because the
switched HPF (D-10) removes the strong near-range returns before the ADC.

**D-9 · USB 2.0 high-speed → STM32F723.** Data rate = $f_s$ × 32 bit × ramp duty =
**51 Mbit/s** during FMCW (27 Mbit/s averaged over the frame). USB full-speed carries
≈ 8 Mbit/s, which would force ≈ 3 ms ramps (PRF ≈ 330 Hz, velocity ambiguity ±1 m/s).
The **STM32F723** has an on-chip USB-HS PHY and three 12-bit 2.4 MS/s ADCs (dual
simultaneous mode for I/Q), so the change from the STM32G431 costs no extra chip.
*(The G431 has the faster ADC but only full-speed USB.)*

## 7 · Baseband

![Baseband filter](../results/system/baseband_response.png)

**D-10 · Switched high-pass filter, per I/Q channel.**

* **FMCW path: 2nd-order HPF at 33 kHz** (= beat of a 10 m target). Above it the response
  is flat; below it rises at 40 dB/decade, which compensates the $R^{-4}$ power (i.e.
  $R^{-2}$ amplitude) of near targets, and rejects the Tx→Rx leakage beat (≈ 170 Hz)
  by 92 dB.
* **CW path: 20 Hz AC coupling.** The micro-Doppler band (≈ 0.2–25 kHz) must pass, and
  the 33 kHz FMCW filter would erase it. The leakage sits at DC in CW and is removed by
  the coupling capacitor.
* An analog switch selects the path per mode. *(The earlier BOM had only a CW-style
  10–20 Hz HPF with an audio LPF; it could not do FMCW at these beat frequencies.)*

**D-11 · LPF 900 kHz, gain 34 dB.** LPF just above the 800 kHz maximum beat (complex
sampling puts aliases in the unused negative band, so a 4th-order filter is enough).
Gain: IF noise is 16 nV/√Hz [C-2]; to keep it at least 2× above the 12-bit
quantisation noise over 1 MHz needs ≥ 29 dB → **34 dB** (thermal noise 11 dB above
q-noise; a 1 m² reflector at 10 m still uses < 2 % of full scale).

**D-12 · Tx–Rx antenna isolation ≥ 40 dB (44 dB at max $P_t$).** The leakage must stay
10 dB below the receiver IP1dB (−28 dBm): with +2.5 dBm after the Tx pad,
$2.5 - (-28 - 10) \approx 40$ dB. This becomes an
**antenna requirement**, verified in the openEMS model of both arrays together (A-4).
The HPF must also sit *before* the main gain stage, or the leakage would saturate it.

## 8 · Polarisation

**D-13 · Circular polarisation, Tx and Rx of opposite hand (IEEE convention).**
CP keeps the echo independent of drone roll. But a single (odd) bounce — a flat panel, a
sphere, most of the drone body — reverses the hand of the wave. An antenna pair of the
*same* hand therefore **rejects the body echo** along with rain and ground clutter.
Receiving the odd-bounce echo needs **Tx RHCP + Rx LHCP** (or the reverse). In the
openEMS patch model (PR #1) this is the `CUT_DIAGONAL` sign: +1 for one array, −1 for the
other. Same-hand CP stays as an optional clutter-rejection experiment; linear
polarisation stays the first-light fallback.

**D-14 · Feed: corporate H-tree with 2×2 sequential rotation.** The single-feed patch is
circular over only 150 MHz and fabrication tolerances move that window by up to ±310 MHz;
rotating the four patches of each 2×2 cell by 0/90/180/270° and feeding them with the same
phase offsets cancels the patch cross-pol, so AR < 3 dB holds over the whole band on every
simulated board. The Rx array is the mirror image of the Tx array (opposite hand, D-13).
Derivation and numbers: [feed network trade study](feed_network_tradestudy.md).

## 9 · Antenna requirements (handed to `antenna/`)

| ID | Requirement | Value | From |
|---|---|---|---|
| A-1 | Band | S11 < −10 dB and AR < 3 dB over 24.05–24.25 GHz | D-1 |
| A-2 | Tx gain | ≈ 17 dBi realized (4×4), EIRP ≤ 20 dBm with the Tx pad | D-3, C-1 |
| A-3 | Rx gain | ≥ 17 dBi realized (4×4, same design as Tx); 8×8 ≥ 22 dBi as upgrade | D-4 |
| A-4 | Tx–Rx isolation | ≥ 40 dB (goal 44 dB) | D-12 |
| A-5 | Polarisation | CP, Tx and Rx opposite hand | D-13 |
| A-6 | Feed loss | ≤ 1.5 dB for the 4×4 corporate feed (budget assumption; trade study estimates 1.8 dB → 16.1 dBic realized, still 109 m, see [feed trade study](feed_network_tradestudy.md)) | link budget |
| A-7 | Interface | 50 Ω GCPW launch at the chip pads | C-2 |

## 10 · Decision summary

| ID | Decision | Driven by | Alternative rejected, and why |
|---|---|---|---|
| D-1 | B = 200 MHz, ΔR = 0.75 m | R-3, C-1, C-2 | 250 MHz: outside VCO range and EU band |
| D-2 | $P_t$ = chip's +6 dBm − 3.5 dB pad, no PA | C-1 | PA: EIRP already over the limit |
| D-3 | Tx 4×4, ≈ 17 dBi, same design as Rx | C-1, one array to design | 2×2 Tx: −1.7 dB, a second array design |
| D-4 | Rx 4×4, ≈ 17 dBi (8×8 upgrade) | R-2, R-7 | 16×16: 5° beam; 8×8 kept as upgrade |
| D-5 | FMCW + CW interleaved | R-4, R-5, C-4 | fast-chirp FMCW: 50 MS/s, > 1 Gbit/s |
| D-6 | 400 µs ramp, 2 kHz PRF | D-8, R-2 | shorter ramps: ADC too slow |
| D-7 | CPI 32 ms × 4 | R-2, R-6, range migration | longer CPI: target leaves its range bin |
| D-8 | 2 MS/s complex, 12 bit | D-6, D-10 | external ADC: unnecessary cost |
| D-9 | USB-HS, STM32F723 | data rate 51 Mbit/s | G431 + USB-FS: 3 ms ramps, ±1 m/s ambiguity |
| D-10 | switched HPF 33 kHz / 20 Hz | D-5, D-12 | single CW-style HPF: unusable for FMCW |
| D-11 | LPF 900 kHz, gain 34 dB | D-8, C-2 | 60 dB (old BOM): clips on clutter |
| D-12 | isolation ≥ 40 dB | C-2 IP1dB | — |
| D-13 | CP, opposite hand | R-1 (body echo) | same hand: rejects the body |
| D-14 | corporate H-tree feed with 2×2 sequential rotation, reactive Ts, Rx = mirror of Tx; single layer 0.168 mm RO4350B (air-suspended aperture-coupled = +0.8 dB upgrade path) | A-1 (AR over 200 MHz with tolerances), D-13 | plain corporate / series feeds: AR < 3 dB only over 150 MHz, 0 % yield with Dk/etch tolerances ([trade study](feed_network_tradestudy.md)) |

## 11 · Open items and risks

| ID | Item | Plan |
|---|---|---|
| O-1 | Rotor RCS / blade-flash level at 24 GHz (classification range 12–78 m) | measure with the first-light board on a real drone at 10–50 m |
| O-2 | Tx power spread (2–10 dBm) vs EIRP limit | relative check at bring-up, then choose the Tx pad value (3.5 dB at typ) |
| O-3 | BGT24LTR11 DIV_OUT level (−20 … −5 dBm) vs ADF4159 RFIN sensitivity | check ADF4159 datasheet; buffer amp footprint |
| O-4 | PLL loop filter: 400 µs ramp + 100 µs reset | ADIsimPLL design |
| O-5 | Feed loss of the 4×4 corporate feed on 0.168 mm RO4350B (closed-form estimate 1.8 dB, [trade study](feed_network_tradestudy.md) §10) | openEMS array model |
| O-6 | EIRP limit text | confirm against current ERC/REC 70-03 and BNetzA allocation |
