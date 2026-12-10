# Tx/Rx coupling of the two 4x4 arrays on the board

Full-wave openEMS (FDTD) model of the Tx and Rx 4x4 arrays (frozen v2b) as placed in
`hardware/floorplan.md`:

- phase centres 40 mm apart, patch-edge gap 14.4 mm (1.16 λ0), array inputs facing each other;
- Rx = mirror image of Tx (opposite CP hand), as on the board;
- RO4350B 0.168 mm substrate over solid ground, cut to a 1 λ0 (12.4 mm) frame around both
  arrays: 90.4 × 50.4 mm. The analog strip below the RF row is left out to keep the model in RAM.

![Geometry and mesh](geometry_mesh.png)

## Results

Port 1 = Tx array input, port 2 = Rx array input. Both reference planes are at the start of
the array's 50 Ω line. Only port 1 is excited.

- **S12 = S21** by reciprocity.
- **S22 = S11** because the structure is mirror-symmetric (Rx is the exact mirror of Tx, and
  the board is symmetric about the mirror line).

![2-port S-parameters](sparams_2port.png)

| 24.05–24.25 GHz | min | max | at 24.15 GHz |
|---|---|---|---|
| S11 = S22 (dB) | −20.8 | −18.6 | −20.0 |
| S21 = S12, coupling (dB) | −33.5 | −32.8 | −32.8 |

The coupling peaks inside the antenna band (−32.8 dB at 24.16 GHz) and falls below −40 dB
outside about 23.3–24.9 GHz. This band shape says it is antenna-to-antenna coupling (space
wave and surface wave), not leakage between the feed lines.

Files: `txrx_coupling.s2p` (Touchstone, RI, 50 Ω), `sparams.csv`, `summary.json`.

## Convergence

The run was stopped at 71 196 timesteps with the field energy at −33.2 dB. The decay had
almost stalled there, the same level as the v2b array run. The check below recomputes the
S-parameters from the port signals truncated at earlier timesteps
(`antenna/openems/txrx_coupling_convergence.py`). Values are the largest change over the
band versus the full run:

| truncated at | ΔS21 max (dB) | ΔS11 max (dB) |
|---|---|---|
| 60 000 timesteps | 0.21 | 0.84 |
| 66 000 timesteps | 0.03 | 0.38 |

S21 is converged to within a few hundredths of a dB.

## What it means

- **Isolation:** about **33 dB** in band, which is **7 dB short of the 40 dB target**.
- **Leakage at the Rx input:** with Pt = +6 dBm (BGT24LTR11 typ.), 6 − 32.8 ≈ **−27 dBm** of
  Tx signal reaches the Rx input through the antennas. At 40 dB isolation it would be −34 dBm.
  The chip's own on-die Tx→Rx leakage adds to this.
- **Effect in FMCW:** the leakage path is short, so it mixes down to DC or a very low beat
  frequency and the IF high-pass removes most of it.
  - What remains is a **DC offset** at the IF output.
  - It also brings **Tx phase noise** into the receiver. Because the delay is short, range
    correlation suppresses most of that phase noise.
  - It also uses up some **receiver headroom**. The real margin has to be checked against
    the Rx input compression point in the BGT24LTR11 datasheet.
- **Ways to get the missing ~7 dB if needed:**
  - a larger gap between the arrays;
  - a grounded via fence or choke between the arrays (against the surface wave);
  - absorber on a radome or wall between Tx and Rx.

## Model limits

- Between the arrays the model has only substrate and ground: no chip, GCPW or via fence.
- No components in the analog strip, and the strip itself is not modelled.
- Ports are at the array inputs, not at the chip pins.
- Copper is modelled as PEC.

## Reproduce

    python antenna/openems/txrx_coupling_openems.py --sub 4x4 --rx mirror --gap 14.4 \
        --board --board-height 50.4 --tag board_frame     # ~66 M cells, ~35 h on an 8 GB Mac
    python antenna/openems/txrx_coupling_convergence.py
