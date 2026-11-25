# Link budget: how far can this radar see a DJI-class drone?

This is step 2 of the [requirements flow-down](requirements_flowdown.md): it turns the
mission ("detect a DJI-class drone at 100–200 m, recognise it by its rotors") into
numbers for the antenna gain, transmit power, noise figure and integration time.

Everything below is computed by [`system/link_budget.py`](../system/link_budget.py) from
the parameters in [`system/params.py`](../system/params.py), where every number is tagged
as **[REQ]** requirement, **[DS]** datasheet, **[REG]** regulation, **[ASSUMP]**
assumption or **[CHOICE]** design choice. Change a number there, run
`python system/link_budget.py`, and the plots and tables below are regenerated.

---

## 1 · The radar equation, in the form used here

For one coherent processing interval (CPI) of length $T_{CPI}$, the matched-filter SNR is

$$
\mathrm{SNR} \;=\; \frac{P_t\,G_t\,G_r\,\lambda^2\,\sigma}{(4\pi)^3\,R^4\,k T_0\,F\,L}\;\cdot\;T_{CPI}
\;=\; \frac{C}{N_0}\,T_{CPI}
$$

* $P_tG_t$ is the **EIRP**. In the EU it is capped at **20 dBm** (100 mW) in 24.05–24.25 GHz
  ([REG] ERC/REC 70-03). This is the single most important constraint of the design:
  extra **Tx** gain buys nothing once the cap is reached, so all additional antenna gain
  must go on **receive**.
* $F$ is the receiver noise figure, $L$ collects the losses (polarisation, windowing,
  atmosphere), and $T_{CPI}$ is the coherent integration time (the Doppler-FFT length).
* Writing it as $C/N_0$ (carrier-to-noise density, dB-Hz) separates *what the hardware
  delivers* from *how long we integrate*.

**Required SNR.** Detection is declared at $P_d = 0.9$, $P_{fa} = 10^{-6}$ per
range–Doppler cell. Albersheim's equation gives 13.1 dB for one CPI, or **8.0 dB per CPI**
when 4 CPIs are integrated non-coherently (the baseline frame, see
[waveform](requirements_flowdown.md#5--waveform-and-timing)). A non-fluctuating
(Swerling 0) target is assumed; a fluctuating drone costs a few dB more, which is one
reason the threshold range carries margin.

## 2 · Inputs

| Quantity | Value | Source |
|---|---|---|
| Target body RCS σ | −20 dBsm (0.01 m²) | [REQ R-1] DJI Mavic/Phantom class at K-band, conservative |
| Tx power $P_t$ | +6 dBm typ (2 … 10 dBm) | [DS] BGT24LTR11N16 datasheet V1.33 |
| Rx noise figure | 10 dB SSB typ (max 18 dB) at 100 kHz IF, +1 dB baseband | [DS] + [ASSUMP] |
| Rx noise figure, CW mode | 17 dB (adds 6 dB of mixer 1/f noise at kHz IF) | [ASSUMP] |
| EIRP limit | 20 dBm | [REG] ERC/REC 70-03 (verify current BNetzA text) |
| Tx antenna | 4×4 patch array, 17.1 dBi realized, behind a 3.5 dB pad → **EIRP 19.6 dBm** | [CHOICE] D-3 |
| Rx antenna | 4×4 patch array (same design), 17.1 dBi realized; 8×8 (22.1 dBi) as upgrade | [CHOICE] D-4 |
| Feed losses (corporate, RO4350B 0.168 mm) | 0.7 / 1.5 / 2.5 dB for 2×2 / 4×4 / 8×8 | [ASSUMP] → openEMS |
| Polarisation + processing loss | 1.5 + 1.5 dB | [ASSUMP] |
| Atmosphere | 0.2 dB/km one way (22.2 GHz water-vapour line) | [PHYS], negligible here |
| CPI | 32 ms (64 chirps), 4 CPIs per detection | [CHOICE] D-7 |

## 3 · The dB ladder

<!-- BEGIN generated: results/system/link_budget_table.md (ladder) -->
| Term | @ 100 m (dB) | @ 200 m (dB) |
|---|---:|---:|
| Tx power P_t (BGT24LTR11 typ) | -24.0 | -24.0 |
| Tx back-off (EIRP limit) | -3.5 | -3.5 |
| Tx antenna gain G_t | +17.1 | +17.1 |
| Rx antenna gain G_r | +17.1 | +17.1 |
| lambda^2 | -38.1 | -38.1 |
| target RCS sigma | -20.0 | -20.0 |
| (4 pi)^3 | -33.0 | -33.0 |
| R^4 | -80.0 | -92.0 |
| atmosphere (two-way) | -0.0 | -0.1 |
| polarisation loss | -1.5 | -1.5 |
| processing loss (window, straddle) | -1.5 | -1.5 |
| 1 / kT0 | +204.0 | +204.0 |
| receiver noise figure | -11.0 | -11.0 |
| **C/N0 (dB-Hz)** | **25.5** | **13.4** |
| coherent integration T_CPI = 32 ms | -14.9 | -14.9 |
| **SNR per CPI (dB)** | **10.6** | **-1.5** |
| required SNR per CPI (Pd 0.9, Pfa 1e-06, 4 CPIs non-coh.) | 8.0 | 8.0 |
| **margin (dB)** | **+2.6** | **-9.5** |
<!-- END generated -->

**Reading:** with the baseline 4×4 / 4×4 antennas the drone body is detected at 100 m
with **+2.6 dB margin**, and **falls 9.5 dB short at 200 m**.

## 4 · Margin vs range: body and rotors

![Link margin vs range](../results/system/link_budget_margin.png)

* **Body (FMCW mode).** Detected to **116 m** with the baseline 4×4 / 4×4 pair, and to
  155 m if the Rx is upgraded to 8×8.
* **Rotors (CW mode, micro-Doppler).** This is what classification needs, and it is the
  **least certain number in the project**, so it is bracketed by two models:
  * *spread model* (pessimistic): the time-averaged rotor RCS (15 dB below the body) is
    spread uniformly over the full ±13.7 kHz blade Doppler band. → ~12 m.
  * *blade-flash model* (optimistic): each blade gives a short specular flash
    (66 µs, peak RCS 10 dB above the body) twice per revolution; ~860 flashes in 0.5 s
    are integrated non-coherently. → ~78 m.

  Published close-range spectrograms of DJI-class drones show flashes as bright as the
  body, which favours the flash model, but the true value must be **measured** with the
  first-light board. The parameters are `ROTOR_REL_DB` and `FLASH_PEAK_REL_DB`.

## 5 · What Rx antenna does the mission need?

![Required Rx gain vs range](../results/system/required_rx_gain.png)

This is the plot that sizes the antenna. With the Tx 4×4 at the EIRP limit, the Rx realized gain
needed to detect the body is read off the curve for the target RCS:

<!-- BEGIN generated: results/system/link_budget_table.md (aperture table) -->
| Rx array | size (mm) | realized gain (dBi) | HPBW (°) | body σ=-20 dBsm | body σ=-15 dBsm | rotors, spread model | rotors, blade-flash model |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2x2 | 15 | 11.9 | 42 | 86 m | 115 m | 9 m | 57 m |
| 4x4 | 30 | 17.1 | 21 | 116 m | 155 m | 12 m | 78 m |
| 8x8 | 60 | 22.1 | 11 | 155 m | 206 m | 16 m | 104 m |
| 16x16 | 119 | 27.1 | 5 | 207 m | 275 m | 22 m | 138 m |
<!-- END generated -->

Every doubling of the array side gives +6 dB directivity, minus ~1 dB more feed loss,
i.e. about **+1.3× range** (R ∝ G^{1/4}), and halves the beamwidth (field of view).

## 6 · Conclusions that flow into the design

1. **100 m (threshold) is closed** for a σ = 0.01 m² body with the 4×4 / 4×4 pair, with
   a thin +2.6 dB margin. An 8×8 Rx would add 5 dB (→ fluctuation loss, real feed loss,
   worse-than-typical NF) without changing anything else in the system.
2. **200 m (objective) is not closed** for σ = 0.01 m² at legal EIRP with a hand-sized
   aperture: it needs a 16×16 Rx array (12 cm, 5° beam) or a larger target.
   It is kept as an *objective*: a Phantom-size drone (σ ≈ −15 dBsm) is seen at 155 m
   with 4×4 and 206 m with an 8×8 Rx.
3. **Tx gain is limited by regulation, not by physics**: the 4×4 Tx runs behind a 3.5 dB
   pad (EIRP 19.6 dBm typ). The pad value follows the measured $P_t$ (datasheet 2–10 dBm),
   so Tx power must be checked at bring-up (open item O-2).
4. **Rotor classification range is the main risk** (12–78 m by model). The design does
   not depend on it for detection; classification at longer range falls back on body
   Doppler and track features (hover, speed, altitude), and micro-Doppler confirms at
   shorter range.
5. **Receiver NF matters less than aperture**: every dB of NF is one dB of Rx gain, but
   the chip NF is fixed; the only free knobs are $G_r$ and $T_{CPI}$, and $T_{CPI}$ is
   capped by range migration (32 ms × 20 m/s = 0.64 m < 1 range bin).

## 7 · Assumptions to retire

| ID | Assumption | Retired by |
|---|---|---|
| A-RCS | body σ = −20 dBsm, rotor −15 dB (mean) / +10 dB (flash peak) | first-light measurements vs a known corner reflector |
| A-FEED | feed loss 1.5 dB (4×4), 2.5 dB (8×8) | openEMS array + feed model (`antenna/openems/`) |
| A-NF | +1 dB baseband, +6 dB flicker penalty in CW | noise-floor capture with the Tx off |
| A-PT | $P_t$ = +6 dBm | relative power check at bring-up (no spectrum analyser: use a calibrated reflector at known range) |
