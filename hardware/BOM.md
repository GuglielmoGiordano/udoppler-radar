# Bill of Materials — Option A board (BGT24LTR11, 24 GHz FMCW)

Starting parts list for the custom-antenna 24 GHz FMCW micro-Doppler radar. The values
(ramp, ADC rate, filter corners, gain, USB speed) come from the
[requirements flow-down](../docs/requirements_flowdown.md); `D-x` tags point to the decision.

The RF front-end (BGT24LTR11 + ADF4159) mirrors Infineon's **Distance2GoL** reference
design (app note **AN615**) — use that schematic for the exact RF matching and PLL
loop-filter values. Prices are indicative single-unit (EU distributors, late 2026);
**verify at order time**. The two patch arrays are **not purchased parts** — they are
etched on the PCB and are the antenna I design in CST.

## 1 · RF front-end
| Ref | Function | Example part | Qty | ~€ | Notes |
|-----|----------|--------------|-----|----|-------|
| U1 | 24 GHz transceiver (VCO · PA · LNA · I/Q mixer) | Infineon **BGT24LTR11N16** | 1 | 8 | TSNP-16 QFN, 2.4×2.4 mm |
| — | RF matching at TX/RX pins | 0402 R/C/L | ~6 | 2 | values from Infineon ref + CST co-sim |
| ANT1/2 | Tx & Rx 4×4 patch arrays (same design; Rx 8×8 as upgrade) | **my design (openEMS)** | — | 0 | etched on the Rogers RF area; Tx–Rx isolation ≥ 40 dB (D-3, D-4, D-12) |
| AT1 | Tx attenuator, 3.5 dB nominal (3 or 4 dB part) | thin-film chip attenuator rated ≥ 26 GHz *(part TBD)* | 1 | 3–10 | keeps EIRP ≤ 20 dBm with the 4×4 Tx; value chosen from measured P_t (D-2, O-2) |

## 2 · FMCW ramp / frequency control
| Ref | Function | Example part | Qty | ~€ | Notes |
|-----|----------|--------------|-----|----|-------|
| U2 | Ramp PLL (fractional-N + chirp generator) | ADI **ADF4159** | 1 | 12 | drives VCO VTUNE: 200 MHz ramp in 400 µs (FMCW) or fixed carrier (CW) (D-5, D-6); RFIN from BGT24 DIV_OUT ÷16 — check level, buffer footprint |
| Y1 | Reference oscillator | 50 MHz **TCXO** | 1 | 3 | PLL reference clock |
| — | Loop filter | 0402 R/C | ~6 | 1 | design with ADIsimPLL for the target chirp |

## 3 · Control / MCU
| Ref | Function | Example part | Qty | ~€ | Notes |
|-----|----------|--------------|-----|----|-------|
| U3 | Microcontroller | ST **STM32F723** (package with on-chip USB-HS PHY) | 1 | 9 | SPI → ADF4159, ramp/mode timing, dual-ADC I/Q at 2 MS/s, CW decimation, **USB 2.0 high-speed** (D-8, D-9). *Was STM32G431: USB full-speed cannot carry the 51 Mbit/s FMCW stream.* |
| — | SWD header, crystal, decoupling | — | — | 2 | programming + clock |

## 4 · Baseband (I and Q)
| Ref | Function | Example part | Qty | ~€ | Notes |
|-----|----------|--------------|-----|----|-------|
| U4 | Dual low-noise, wide-band op-amp | ADI **ADA4807-2** (or ≥ 100 MHz GBW, ≤ 5 nV/√Hz) | 2 | 6 | HPF first, then gain **34 dB** in two stages, 4th-order LPF **900 kHz** (D-10, D-11). *OPA2388 (10 MHz GBW) is too slow for 800 kHz beats at this gain.* |
| U7 | Analog switch, dual SPDT | TI **TS5A23157** | 2 | 2 | selects HPF per mode: 2nd-order 33 kHz (FMCW) / 20 Hz AC coupling (CW) (D-10) |
| — | Filter passives | 0402 R/C | ~20 | 2 | identical I and Q chains |

## 5 · ADC
| Ref | Function | Example part | Qty | ~€ | Notes |
|-----|----------|--------------|-----|----|-------|
| — | MCU internal 12-bit ADCs, dual simultaneous mode | (in U3) | — | 0 | 2 MS/s per channel; thermal noise 11 dB above quantisation noise at 34 dB gain (D-8) |
| U5 | External ADC *(optional)* | dual simultaneous-sampling, ≥ 2 MS/s | 1 | 5–15 | only if the measured dynamic range is short. *The audio codec option (PCM1808) is dropped: 48 kHz cannot sample FMCW beats.* |

## 6 · Power & interface
| Ref | Function | Example part | Qty | ~€ | Notes |
|-----|----------|--------------|-----|----|-------|
| U6 | LDO 3.3 V | TI **TLV73333** / AP2112 | 1 | 1 | from USB 5 V |
| J1 | USB-C connector | — | 1 | 1 | power + data to host, USB 2.0 HS (90 Ω differential routing) |
| — | Decoupling capacitors | 0402/0603 | ~20 | 2 | per rail |
| FB1, FB2, FB3 | Ferrite beads (VBUS→VBUS_F RF LDO, 3V3_RF→3V3_A, VBUS→VBUS_D digital LDO) | Murata **BLM18PG221SN1D** (0603, 220 Ω @ 100 MHz, 1.4 A) | 3 | 0.3 | LCSC C80165 |
| U11 | USB ESD protection (D+, D−, VBUS) at J1 | ST **USBLC6-2SC6** (SOT23-6L) | 1 | 0.3 | flow-through, next to the connector |

## 7 · PCB / fabrication
| Item | Spec | Vendor | ~€ | Notes |
|------|------|--------|----|-------|
| PCB | Hybrid **Rogers RO4350B (RF/antenna) + FR4**, controlled impedance | PCBWay / Eurocircuits | 30–60 | antenna + feed on Rogers; rest on FR4 |
| Assembly | SMT, consigned BGT24LTR11 | PCBWay PCBA *(or self-reflow)* | varies | fine-pitch QFN with exposed pad |

## Indicative total
**~€70–100** in parts + **~€30–60** PCB (one board, ex-assembly).

## Design references
- Infineon **AN615** — Distance2GoL (BGT24LTR11 + ADF4159 FMCW reference schematic)
- Infineon **BGT24LTR11** datasheet — RF pins, matching, power
- ADI **ADF4159** datasheet + **ADIsimPLL** — loop-filter & ramp design

## Open items
- [ ] Lock RF matching values from openEMS + Infineon reference (UG133248)
- [ ] Loop-filter design (ADIsimPLL) for the chosen chirp bandwidth/time
- [x] MCU internal ADC rate vs. external ADC decision → internal, 2 MS/s (D-8)
- [ ] BGT24LTR11 DIV_OUT level vs ADF4159 RFIN sensitivity (O-3)
- [ ] Confirm STM32F723 package/part number with the on-chip HS PHY
- [ ] Finalize patch-array geometry in openEMS → export to KiCad
