# Bill of Materials — Option A board (BGT24LTR11, 24 GHz FMCW)

Starting parts list for the custom-antenna 24 GHz FMCW micro-Doppler radar.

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
| ANT1/2 | Tx & Rx patch arrays | **my design (CST)** | — | 0 | etched on the Rogers RF area; co-designed with the feed |

## 2 · FMCW ramp / frequency control
| Ref | Function | Example part | Qty | ~€ | Notes |
|-----|----------|--------------|-----|----|-------|
| U2 | Ramp PLL (fractional-N + chirp generator) | ADI **ADF4159** | 1 | 12 | drives VCO VTUNE, generates the FMCW ramp |
| Y1 | Reference oscillator | 50 MHz **TCXO** | 1 | 3 | PLL reference clock |
| — | Loop filter | 0402 R/C | ~6 | 1 | design with ADIsimPLL for the target chirp |

## 3 · Control / MCU
| Ref | Function | Example part | Qty | ~€ | Notes |
|-----|----------|--------------|-----|----|-------|
| U3 | Microcontroller | ST **STM32G431** (or Infineon XMC4700) | 1 | 6 | SPI → ADF4159, ramp timing, ADC sampling, USB |
| — | SWD header, crystal, decoupling | — | — | 2 | programming + clock |

## 4 · Baseband (I and Q)
| Ref | Function | Example part | Qty | ~€ | Notes |
|-----|----------|--------------|-----|----|-------|
| U4 | Dual low-noise op-amp (one per I/Q pair) | TI **OPA2388** / OPA2387 | 2 | 3 | HPF (~10–20 Hz) + gain (~60 dB) + anti-alias LPF |
| — | Filter passives | 0402 R/C | ~20 | 2 | identical I and Q chains |

## 5 · ADC
| Ref | Function | Example part | Qty | ~€ | Notes |
|-----|----------|--------------|-----|----|-------|
| — | MCU internal 12-bit ADC | (in U3) | — | 0 | sufficient for the first build |
| U5 | External ADC / stereo codec *(optional)* | PCM1808 / ADS8688 | 1 | 5–15 | upgrade for dynamic range / sync sampling |

## 6 · Power & interface
| Ref | Function | Example part | Qty | ~€ | Notes |
|-----|----------|--------------|-----|----|-------|
| U6 | LDO 3.3 V | TI **TLV73333** / AP2112 | 1 | 1 | from USB 5 V |
| J1 | USB-C connector | — | 1 | 1 | power + data to host |
| — | Decoupling capacitors | 0402/0603 | ~20 | 2 | per rail |
| FB1, FB2, FB3 | Ferrite beads (VBUS→VBUS_F RF LDO, 3V3_RF→3V3_A, VBUS→VBUS_D digital LDO) | Murata **BLM18PG221SN1D** (0603, 220 Ω @ 100 MHz, 1.4 A) | 3 | 0.3 | LCSC C80165 |
| U11 | USB ESD protection (D+, D−, VBUS) at J1 | ST **USBLC6-2SC6** (SOT23-6L) | 1 | 0.3 | flow-through, next to the connector |

## 7 · PCB / fabrication
| Item | Spec | Vendor | ~€ | Notes |
|------|------|--------|----|-------|
| PCB | Hybrid **Rogers RO4350B (RF/antenna) + FR4**, controlled impedance | PCBWay / Eurocircuits | 30–60 | antenna + feed on Rogers; rest on FR4 |
| Assembly | SMT, consigned BGT24LTR11 | PCBWay PCBA *(or self-reflow)* | varies | fine-pitch QFN with exposed pad |

## Indicative total
**~€60–90** in parts + **~€30–60** PCB (one board, ex-assembly).

## Design references
- Infineon **AN615** — Distance2GoL (BGT24LTR11 + ADF4159 FMCW reference schematic)
- Infineon **BGT24LTR11** datasheet — RF pins, matching, power
- ADI **ADF4159** datasheet + **ADIsimPLL** — loop-filter & ramp design

## Open items
- [ ] Lock RF matching values from CST + Infineon reference
- [ ] Loop-filter design (ADIsimPLL) for the chosen chirp bandwidth/time
- [ ] MCU internal ADC rate vs. external ADC decision
- [ ] Finalize patch-array geometry in CST → export feed to KiCad
