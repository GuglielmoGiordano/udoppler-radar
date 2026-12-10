# Board floorplan v1 (discussion draft)

First floorplan of the complete radar board: one PCB that carries the two 4×4 CP arrays,
the BGT24LTR11 transceiver, the ADF4159 ramp PLL, the I/Q baseband, the MCU, USB and power.
This is a **placement and stackup proposal to agree on before the KiCad schematic**, not a
layout. Numbers come from `system/params.py`, `hardware/BOM.md` and the antenna model
(`antenna/openems/patchsim/ring_array4x4.py`, v2 parameters).

![Floorplan v1](../results/hardware/floorplan_v0.png)

*Regenerate with `python hardware/floorplan/draw_floorplan.py`. The arrays in the figure are
drawn from the real `RingArray4x4` geometry, so the sketch follows the antenna design.*

## 1 · Board at a glance

| Item | Proposal |
|---|---|
| Size | **90.4 × 67.2 mm**, 4 × M3 holes in the corners, **double-sided assembly**: RF and analog on L1, all digital on L4 |
| Zones | RF/antenna row on top (90.4 × 43 mm), low-frequency strip below (90.4 × 24 mm): analog on L1, digital on L4. Nothing on L4 under the arrays |
| Arrays | Rx 4×4 · chip · Tx 4×4 on one horizontal line; phase centres 40 mm apart (3.2 λ) |
| Edge gap | 14.4 mm = **1.16 λ** between the array edges (inside the 0.7–1.2 λ target) |
| Frame | **1 λ (12.4 mm)** from the outer patches to the board edge on the free sides (left, right, top), so edge diffraction and surface-wave reflections stay small (was 5.2 mm = 0.42 λ). Below the arrays the ground (IN2) simply continues into the analog strip. Between the arrays the chip via fence stays ≥ 3 mm from both array edges |
| Stackup | Multi-CB 4L-H01: RO4350B 168 µm / FR4 / RO4350B 168 µm, 4 layers, 1.55 mm |
| Beam | broadside, out of L1; the USB cable leaves from the bottom edge, on the back side |

## 2 · Stackup — Multi-CB 4L-H01 (decided 2026-12-06)

Fab: **Multi-CB**, defined hybrid build **4L-H01** ([buildup and impedance PDF](https://www.multi-circuit-boards.eu/fileadmin/pdf/leiterplatten_lagenaufbau/Multi-CB_Definierter_Lagenaufbau-Hybrid_Impedanzen_en.pdf)).
JLCPCB was ruled out: its Rogers offer is RO4350B 2-layer only (0.51 / 0.76 / 1.52 mm), no
0.168 mm core and no hybrid. PCBWay builds hybrids only on a custom quote.

| Layer | Material | Use |
|---|---|---|
| L1 | Cu 18 µm + plating → 35 µm | arrays, feeds, RF chip, PLL, TCXO, analog baseband |
| — | **RO4350B core 168 µm** | the substrate of every antenna simulation (design Dk 3.66) |
| IN2 | Cu 18 µm | **solid GND**, never cut: antenna ground and RF reference |
| — | FR4 prepreg 1080 + 2116, 200 µm | |
| — | FR4 core 710 µm | stiffness |
| — | FR4 prepreg 1080 + 2116, 200 µm | |
| IN3 | Cu 18 µm | GND, reference for L4 |
| — | RO4350B core 168 µm | makes the build symmetric (no bow) |
| L4 | Cu 18 µm + plating → 35 µm | all digital: MCU, USB, regulators, SWD; V_TUNE, power pours. Empty under the arrays |

Total ≈ 1.55 mm (±10 %). The stackup is ordered by what each choice constrains:

1. **L1 dielectric is fixed by the antennas**: every array result is on 0.168 mm RO4350B.
   It also gives a 50 Ω line (0.35 mm) close to the 0.5 mm pin pitch of the chip, weak feed
   radiation and weak surface waves, which already helps the Tx–Rx isolation.
2. **IN2 is a solid ground right under L1**: the reference for patches, microstrip and GCPW.
3. **Below IN2 the RF field is gone**, so FR4 is fine there; it gives stiffness and cost.
   RO4350B laminates with the FR4 process, PTFE would not.
4. **Two grounds (IN2, IN3)**: power is small (≈ 260 mA), so it goes as pours on L4/L1
   in the low-frequency zone instead of a power plane, and every signal layer keeps a
   solid ground reference.
5. **Symmetric Rogers/FR4/Rogers** balances the CTE mismatch, so the board stays flat.

**Line geometry on L1 (over IN2)**, from `hardware/stackup/lines_4lh01.py` and the Multi-CB table:

| Line | Multi-CB table (Dk 3.48, 35 µm Cu) | Our model (Dk 3.66, zero thickness) |
|---|---|---|
| Microstrip 50 Ω | 0.350 mm | 0.368 mm |
| GCPW 50 Ω | 0.315 mm, gap 0.185 mm | 0.352 mm, gap 0.185 mm |
| Differential 90 Ω (USB-HS) | 0.315 mm, space 0.265 mm | — |

The ~0.02–0.04 mm difference is mainly the 35 µm copper, which the openEMS runs model
as a zero-thickness sheet. Real lines therefore come out ~2–3 Ω lower than simulated. The
finest feature, the 0.107 mm 94 Ω patch transformer, is just above Multi-CB's 100 µm
standard minimum for 35 µm copper (90 µm in special production). Before release:
order impedance control (±10 %) and re-check the antenna feed with 35 µm copper.

## 3 · Chip placement and RF routing

The BGT24LTR11N16 package (TSNP-16-9, 2.4 × 2.4 mm, datasheet V1.33 Fig. 2/3/5) has
**5 pads on two opposite sides and 3 on the other two**, plus a 1.5 × 1.5 mm centre pad.
RX (pin 3) and TX (pin 11) sit in the middle of the two 5-pad sides, each between two VEE
pins (a ground–signal–ground launch), so the Tx | chip | Rx plan needs no crossing:

| Side | Pins | Goes to |
|---|---|---|
| West (5) | 1 VCC · 2 VEE · **3 RX** · 4 VEE · 5 TX_ON | Rx array |
| South (3) | 6 IFQ · 7 IFI · 8 DIV_OUT | baseband and PLL, down the corridor |
| East (5) | 9 VCC_DIV · 10 VEE · **11 TX** · 12 VEE · 13 R_TUNE | Tx pad, Tx array |
| North (3) | 14 V_TUNE · 15 V_PTAT · 16 VCC_PTAT | loop-filter output (V_TUNE, via L4) |

Footprint (Fig. 5): 0.25 × 0.25 mm pads on a 2.1 mm grid, pitch 0.5 mm, centre pad
1.5 × 1.5 mm (assumed GND, the datasheet does not name it), paste 1.3 × 1.2 mm on it.
RX and TX are on the chip axis, so with the chip at the array-port height both RF lines are
straight.

* **Array orientation.** The array model has its input on the −y edge. The Tx array is
  rotated by −90° so the input faces the chip (west); the Rx array is the mirror image of the
  Tx array about the board centre line, which gives the opposite CP hand and puts its input
  facing the chip (east). Rotating a whole SR array does not change its hand.
* **RF lines.** Each array input lands 0.67 mm above the array axis, so both inputs and the
  chip lie on one line. Pin → array input is ~6 mm on each side (≈ 0.2 dB at 0.33 dB/cm):
  GCPW launch at the pin, matching structure, then a taper to the 50 Ω microstrip
  (0.35–0.37 mm, see §2) of the array input.
* **Matching.** Infineon's user guide UG133248 gives the RX/TX matching structures for its
  eval board on **0.254 mm** RO4350B (50 Ω = 0.52 mm). They must be **redone for 0.168 mm**;
  the RX/TX pin impedance is still unconfirmed.
* **Array input impedance.** The v2 array shows Zin ≈ 40 Ω. Either the array input section
  is retuned to 50 Ω (the v3 input section idea) or the match at the chip absorbs it.
* **Tx attenuator (AT1): left out for now** (2026-12-06). The Tx line runs straight from the TX
  match to the array. Without the ~3.5 dB pad the EIRP is about 22 dBm (Pt +6 dBm typ. + 16 dBic),
  above the 20 dBm limit, so the prototype must not be radiated into free space until a pad is
  added (or measured Pt shows it is not needed). Keep ≥ 2 mm of straight GCPW on the Tx line so a
  series attenuator can be added later.
* **Via fences.** Around the chip zone (open only where the two RF lines leave), along both
  sides of each GCPW, along the board edge and between the RF row and the low-frequency
  zone; ≤ 1 mm pitch (< λg/8) in the RF zone.

### RF connections to U1 (in the KiCad project)

| Item | Implementation |
|---|---|
| Line type | **GCPW**: 0.315 mm signal, 0.185 mm gap to the L1 ground pour, over IN2 (Multi-CB table for 50 Ω, 35 µm Cu) |
| Launch | 0.25 mm wide (= pad width) for the first 0.45 mm from pins 3 (RX) and 11 (TX), then 0.315 mm |
| Length | ≈ 5 mm per side, straight along the chip axis, to the array port pad at the keep-out edge, where the array's 0.35 mm microstrip begins |
| Ground | pour on L1 in the corridor between the keep-outs, tied to pins 2, 4, 10, 12 and the centre pad (VEE) |
| Via fence | 0.5 / 0.25 mm GND vias, both sides of each line, 0.9 mm off the axis, 0.8 mm pitch (< λg/8); four vias in the centre pad |
| Nets | `RF_RX` (pin 3 → ANT1), `RF_TX` (pin 11 → ANT2), `GND`; net class RF50 with DRC rules in `udoppler-radar.kicad_dru` |

Fab notes: the centre-pad vias are via-in-pad, ask Multi-CB to plug or tent them. The 0.175 mm
gap between pins 3/11 and the centre pad comes from the datasheet footprint (pad 17 = 1.5 mm).

### All other U1 pins, PLL and power (KiCad, no schematic yet: nets are assigned in the script)

| U1 pin | Connection |
|---|---|
| 1 VCC, 9 VCC_DIV | `3V3_RF`, 1 µF each (C1 north, C2 south), fed from an L4 trunk |
| 2, 4, 10, 12 VEE | short grounded stubs (0.25 mm, ≈ 0.9 mm) to a via, beside the RX and TX pins: the **compensation stubs** of UG133248 §3.4. Length is a starting value, to tune by simulation |
| 5 TX_ON | to test point TP3 (MCU GPIO in the next step); internal pull-up keeps TX on |
| 6 IFQ, 7 IFI | straight south on L1 to test points TP2 / TP1 (the baseband input comes with the schematic) |
| 8 DIV_OUT | 50 Ω microstrip 0.35 mm, 0.25 mm at the pad, 100 pF to ADF4159 RFINA (pin 5), 100 pF on RFINB |
| 13 R_TUNE | 16 kΩ to GND (value from the datasheet test condition, verify) |
| 14 V_TUNE | from the ADF4159 loop filter, through an L4 lane east of the chip |
| 15 V_PTAT | not connected (VCC_PTAT = 0 V) |
| 16 VCC_PTAT | 0 Ω to GND: divider ratio 16 (DIV_OUT ≈ 1.5 GHz) |

**Crossing the RF lines.** The two GCPWs split the corridor into a north and a south half, so
everything that has to cross goes on L4 (B.Cu), screened from L1 by the IN2 ground plane:
the `3V3_RF` trunk (west lane, 3.7 mm from the chip axis) and V_TUNE (east lane, 4.2 mm).
The via fence is interrupted there (gaps of 1.6 mm east, 2.4 mm west, < λg/2).

**PLL (U2 ADF4159).** DIV_OUT → RFIN, CP → third-order passive loop filter (C21, R21+C22,
R22+C23, values **TBD, ADIsimPLL**) → V_TUNE, RSET 5.1 kΩ, REFIN from the TCXO Y1 through
100 pF, supplies AVDD/VP/DVDD/SDVDD on `3V3_RF` (digital pins on the RF rail for now).
SPI, CE, MUXOUT, TXDATA have nets but no tracks until the MCU is connected.

**Power.** Two LDOs on L4, both TLV75733P, each behind its own entry ferrite at the USB-C
corner: U9 `3V3_D` through FB3 (`VBUS_D`), U8 `3V3_RF` through FB1 (`VBUS_F`, 10 µF + 1 µF),
so the cable noise is filtered before either regulator and the MCU load current does not
modulate the RF regulator's input. `3V3_RF` feeds U1, U2, Y1 over a 0.4 mm L4 trunk;
ferrite FB2 makes `3V3_A` for the I/Q baseband. FB1/FB2: Murata BLM18PG221SN1D (0603,
220 Ω at 100 MHz, 1.4 A, 0.1 Ω DC). USB CC resistors, D± and the MCU supply come with the
MCU / schematic step.

**USB-C entry corner (EMC, 2026-12-08).** Everything that touches the cable sits in the
south-west corner between J1 and the MCU: the ESD array U11 (USBLC6-2SC6) on D+/D- and VBUS,
the CC pull-downs R403/R404 and two ferrites, FB1 (`VBUS_F` → U8, RF) and FB3 (`VBUS_D` → U9,
digital). Raw VBUS never leaves the corner, so the USB cable noise is not carried along the
board and an ESD strike is clamped before the MCU; the two branches still have separate
ferrites, so the MCU load current does not modulate the RF regulator's input.
The power entry is routed by the generator (`power_entry()`, kept in every routing mode):
VBUS from both J1 VBUS pad pairs through vias to a 0.4 mm trunk on L1 (so the D±/CC area
of L4 stays free) and back down next to U11 pin 5, FB1 and FB3; VBUS_D from FB3 along one L4
trunk to U9 IN/EN and C32; 3V3_D from U9 OUT to C33, to J2 pin 1 and into the In2.Cu island
at its north-west corner; one GND via per GND pad.

**Ground.** GND pour on L1 over the whole low-frequency strip and the corridor, 78 stitching
vias on a 4 mm grid where there is room.

DRC (KiCad 10.99, refill zones): 0 errors, 0 unconnected; only silkscreen warnings and the
J2 library mismatch.

Open points on this part: DIV_OUT level (−14 dBm typ. into 50 Ω, 60 mVpp min) against the
ADF4159 RFIN sensitivity at 1.5 GHz (O-3); the compensation stub length; the ADF4159 centre
pad (2.7 mm in the KiCad footprint, ≈ 2.1 mm in the datasheet drawing); loop filter values.

### Tx–Rx isolation

The 14.4 mm corridor between the arrays (1.16 λ) is the main isolation feature, together
with the via fences and the opposite CP hands. Two points to keep in mind:

1. UG133248 §3.4 reports that on the eval board TX–RX isolation is about **25 dB**, and about
   **35 dB** with grounded compensation stubs next to the TX pin. That path (package and
   pins) does not go through the antennas, so it can dominate the leakage whatever the
   array-to-array coupling is. With Pt = +6 dBm, 35 dB gives −29 dBm at RX, close to the
   −28 dBm IP1dB. This has to enter the leakage budget (`TX_RX_LEAK_PATH`,
   `IP1DB_BACKOFF_DB` in `params.py`) and the compensation stubs must be part of our chip
   footprint.
2. The ≥ 44 dB array-to-array target is verified by a Tx+Rx full-wave run (both arrays,
   corridor, fences). This needs the Mac after the current far-field run.

## 4 · Low-frequency strip (analog on L1, digital on L4)

Both faces are RO4350B 168 µm over a solid ground (IN2 for L1, IN3 for L4), so the board
has no "FR4 zone": the split is only a placement rule. The digital parts go on the back so
that MCU, USB and regulators sit behind two ground planes (IN2, IN3) from the PLL, the TCXO
and the baseband input on the front. Nothing is placed on L4 under the arrays, which keeps
the back of the antennas a clean ground. Cost: two reflow passes (fine for a hand-assembled
prototype); the strip is only 24 mm high.

* **I/Q baseband** on L1, one channel on each side of the U1 corridor: I east of it
  (x ≈ 45–53 mm), Q west of it above the MCU (x ≈ 18–30 mm). 2 × ADA4807-2, 2 × TS5A3157
  (one SPDT mode switch per channel), VREF buffer ADA4807-1, 3V3_A through a ferrite.
  Details and values: section 4.1.
* **PLL** (ADF4159, LFCSP-24) south-east, next to DIV_OUT (pin 8 is the east end of the
  south side). DIV_OUT → RFIN is a short 50 Ω line at 1.5 GHz, with room for a buffer amp
  footprint (O-3: DIV_OUT level vs RFIN sensitivity). The loop filter sits at the PLL; its
  last RC is placed next to pin 14 and V_TUNE runs up the corridor on L4 (under IN2/IN3, shielded from the RF). TCXO next to
  the PLL, away from the Rx side.
* **Divider ratio.** DIV_OUT gives ÷16 only with **VCC_PTAT = 0 V** (datasheet Table 6;
  3.3 V gives ÷8192). V_PTAT stays unused because the PLL drives V_TUNE.
* **MCU** (STM32F723VET6, LQFP-100) on **L4**, south-west. The I/Q signals go down through
  vias next to the baseband block, SPI and reference clock go to the PLL the same way.
* **USB-C** on L4 at the bottom edge, with the HS pair (0.315 / 0.265 mm, 90 Ω over IN3)
  kept short to the MCU. SWD (Tag-Connect) and the HSE crystal are also on L4.
* **Power** (L4): VBUS → ferrite → two LDOs, 3V3_RF (low noise, BGT24 + ADF4159 + TCXO) and
  3V3_D (MCU, USB). Budget ≈ 260 mA (`docs/architecture.md`).

### 4.1 · Digital side and I/Q baseband (KiCad, commit fdbcb08)

**I/Q baseband (L1).** Per channel: IF (1 kΩ source) → two parallel high-pass paths →
TS5A3157 → ADA4807 half B (non-inverting, +17 dB) → ADA4807 half A (MFB low-pass) → 47 Ω /
470 pF → MCU ADC. The values come from `hardware/baseband/baseband_design.py`
(`results/hardware/baseband/baseband_values.txt`, `baseband_response.png`):

| Path | Parts | Result |
|---|---|---|
| FMCW (switch on NO, MODE_SEL high) | C_A 1.5 nF / R_A 4.7 kΩ, C_B 150 pF / R_B 47 kΩ | 34.0 dB, −3 dB 30.7 kHz … 878 kHz; 170 Hz leakage beat rejected by 82 dB |
| CW (switch on NC) | C_CW 470 nF / R_CW 16 kΩ | 36.9 dB, −3 dB 19.6 Hz … 697 kHz |
| Stage 1 | R_G 1 kΩ, R_F 10 kΩ, C_F 6.8 pF | +17 dB |
| MFB low-pass | R1 1 kΩ, R2 6.8 kΩ, R3 2.2 kΩ, C1 220 pF, C2 10 pF | f0 903 kHz, Q 0.75 |

VREF = 3V3_A / 2 (10 k / 10 k + 1 µF, buffered by U6). The I channel is mirrored, so both
mode switches (U5, U10) sit on the outer side, next to the CW node.

**MCU and digital (L4).** STM32F723VET6 at (25.2, 12) mm. Pin use (LQFP-100):

| Function | Pins |
|---|---|
| ADF4159 SPI1 | PA4 (28) LE, PA5 (29) SCK, PA7 (31) MOSI; PC4 (32) CE; PB0 (34, TIM3_CH3) TXDATA; PA3 (25) MUXOUT |
| Radar control | PB1 (35) TX_ON, PB2 (36) MODE_SEL |
| ADC | PA0 (22) ADC_I, PC5 (33) ADC_Q |
| Clock / reset | PH0/PH1 (12/13) 25 MHz crystal Y2 with 12 pF, NRST (14) 100 nF, BOOT0 (94) |
| USB-HS (internal PHY) | PB14/PB15 (56/57), REXTPHYHS (53) 3.0 kΩ, V12PHYHS (55) 2.2 µF, VDDPHYHS (54) |
| SWD (Tag-Connect TC2030) | PA13 (72) SWDIO, PA14 (76) SWCLK, PB3 (89) SWO, NRST |
| Supplies | VDD on 3V3_D, VDDA / VREF+ on 3V3_A, VCAP1/2 2.2 µF each |

* **3V3_D on an L3 island.** Under the MCU only, IN3 is a 3V3_D copper island instead of
  GND (IN2 stays a solid ground under everything). Each MCU supply pad drops into it with
  its own via; this removes the supply ring that would otherwise box in the MCU pins.
  Since IN3 is the reference plane of every L4 track, the island is kept away from fast
  signals (2026-12-08, EMC): IN3 stays GND under the USB-HS pair (notch over MCU pins 55–62
  and the ESD array U11), under the 25 MHz crystal Y2 and its traces (indent at x 34), under
  the USB-C corner and under J2. No fast L4 track crosses a plane edge. U9 (TLV75733P,
  3V3_D) sits right after FB3, north of J2: VBUS_D stays ~8 mm long and the 3V3_D output
  (C33) reaches the island at its north-west corner and J2 pin 1 within a few mm; the MCU
  pins are fed by the plane, so the LDO's distance from them does not matter.
* **USB-HS pair.** Netclass `USB_HS` = 0.315 mm / 0.265 mm gap, 90 Ω differential on
  0.168 mm RO4350B over IN3 (Multi-CB table); J1 → U11 → pins 56/57, about 12 mm, over GND.
  REXT (R401), V12PHY (C411) and the pin-54 decoupling (C412) sit south of the pair, within
  2 mm of their pins, so nothing crosses it.
* **PLL bus.** The six ADF4159 control lines are hand-laid on L1 as one bus along the
  south edge (y 3.1–5.35 mm). The MCU pins were chosen so that the bus order matches the
  pin order; one L4 hop swaps CLK and DATA at the ADF4159 end. The MCU ends are dog-bone
  vias in two staggered rows, so no pin can be boxed in.
* **USB-C.** J1 sits next to the MCU (x 9.5 mm). D+ pads are joined on L1 through two vias,
  D− over them on L4; CC1/CC2 have 5.1 kΩ pull-downs inside the VBUS fork. The HS pair is
  short (≈ 9 mm) but **not impedance controlled** yet (routed at 0.25 mm by the router).
* **TCXO.** Y1 moved east of U2; REF crosses the PLL bus on L4.
* **Mounting holes.** The two south holes (H1, H2) are raised to y = 12.5 mm, because the
  USB-C receptacle now fills the south-west corner.
* **Routing.** (Only with `UDR_ROUTING=all`, see section 6.) Everything without a hand-laid track is routed by `hardware/kicad/router.py`
  (two layers, 0.05 mm grid, clearance-aware, rip-up and reroute). Signal tracks 0.15 mm,
  supplies 0.25 mm, clearance 0.13 mm (Multi-CB standard is 0.10 mm).
  `hardware/kicad/preview.py` draws the copper without KiCad.

**To check before ordering.** REXT (3.0 kΩ) and VCAP values against the ST datasheet;
ADF4159 exposed-pad size; loop filter values (ADIsimPLL); USB-HS pair as a 90 Ω
differential pair; the analog tracks over the MCU (Q channel) cross L4 digital only through
two ground planes, but a review in KiCad is worth it.

## 5 · Open decisions

| # | Decision | Proposal |
|---|---|---|
| L-1 | Array pitch / edge gap | 40 mm / 1.16 λ (best isolation in the target range). 0.8 λ would save ~4 mm in width. |
| L-2 | Assembly | **Decided 2026-12-06:** double-sided, digital on L4, 90.4 × 67.2 mm. |
| L-3 | Surface finish / mask | Immersion silver, or ENIG if the fab only offers that (the nickel adds loss at 24 GHz); no solder mask on the RF zone. |
| L-4 | 50 Ω interface | Retune the array input to 50 Ω so that chip match and array can be verified separately. |
| L-5 | Tx pad part | **Deferred.** Thin-film chip attenuator rated ≥ 26 GHz or a printed resistive pad, added after the first Pt measurement (O-2). |
| L-6 | MCU package | STM32F723VET6, LQFP-100 14 × 14 mm (all STM32F723 parts have the HS PHY; check pin-out in CubeMX). |
| L-7 | Test access | A U.FL or test pad on DIV_OUT (1.5 GHz), to check the VCO with a cheap SDR/counter, since there is no VNA. |
| L-8 | Fab | **Decided:** Multi-CB 4L-H01. |

## 6 · KiCad project

`hardware/kicad/generate_kicad.py` writes the KiCad project from these numbers:
`udoppler-radar.kicad_pro` (design rules, net classes RF50 / USB_HS / Power),
`udoppler-radar.kicad_pcb` (outline, 4L-H01 stackup, GND planes on IN2 and IN3, antenna
keep-out rule areas, all 106 footprints placed on L1 or L4), `udoppler-radar.kicad_dru` (RF width and gap
rules) and the project library `udoppler.pretty` (BGT24LTR11N16, Tx/Rx antenna black boxes).
There is no schematic yet: nets are assigned by the script (`PART_NETS`), and the U1, PLL and power connections are routed as described in section 3.

**Routing mode (2026-12-07).** By default the generator now writes only the copper of U1
(RF launches and fences, U1 pins to C1/C2/R1/R3, TX_ON/IF test points, DIV_OUT to C6,
V_TUNE to the loop filter): every other part keeps its footprint and its nets, so the rest
is routed by hand in KiCad (ratsnest). `UDR_ROUTING=all python3 hardware/kicad/generate_kicad.py`
restores the full automatic routing of section 4.1 (DRC-clean at commit 297e74c).

## 7 · Next steps

1. Agree L-1 … L-8.
2. Export the arrays from the Python model straight to KiCad footprints (`.kicad_mod`
   polygons), so KiCad and openEMS use the same geometry.
3. Chip footprint + GCPW launch + matching on 0.168 mm, sim in openEMS.
4. Tx+Rx isolation run (both arrays, corridor, fences), after the current Mac run.
5. KiCad schematic from `hardware/BOM.md`, then placement following this floorplan.
