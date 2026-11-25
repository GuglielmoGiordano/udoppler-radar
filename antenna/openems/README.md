# openEMS models — 24 GHz CP patch antenna

Full-wave FDTD models of the radar antenna, written in Python for
[openEMS](https://openems.de) (open-source EC-FDTD solver, CSXCAD geometry).
They replace a commercial solver (CST/FEKO) so that every result in this repo can be
reproduced by anyone with free tools.

| Script | What it models | Outputs (`results/antenna/…`) |
|--------|----------------|-------------------------------|
| [`cp_patch_24ghz.py`](cp_patch_24ghz.py) | single corner-truncated CP patch, RO4350B 0.168 mm, 50 Ω lumped feed | S11, Zin + Smith, axial ratio vs f, RHCP/LHCP gain, pattern cuts, `.s1p`, `summary.json` |

## How an openEMS script works (the 6 steps)

Every openEMS script, including the official tutorials, follows the same recipe:

1. **FDTD object**: `openEMS(NrTS, EndCriteria)` sets the max number of time steps and the
   energy-decay stop criterion; `SetGaussExcite(f0, fc)` defines a Gaussian pulse covering
   `f0 ± fc`; `SetBoundaryCond([...])` sets the 6 box walls (`PML_8` = absorbing).
2. **Geometry (CSXCAD)**: `CSX.AddMaterial(...)`, `CSX.AddMetal(...)` create *properties*;
   `.AddBox(...)` / `.AddPolygon(...)` attach *primitives* (shapes) to them, with a priority.
3. **Ports**: `FDTD.AddLumpedPort(...)` places a source + 50 Ω termination; this is where
   S11 and Zin come from.
4. **Mesh**: a rectilinear grid. Put lines exactly on metal edges and ports, keep it fine
   (≤ λ/20 in the dielectric, much finer on small features), then `SmoothMeshLines` grades
   the rest. The mesh is the #1 cause of wrong results, so always look at it first.
5. **NF2FF box**: `FDTD.CreateNF2FFBox()` records fields on a closed surface; after the run,
   `CalcNF2FF(...)` turns them into far-field patterns, directivity and polarization.
6. **Run & post-process**: `FDTD.Run(path)` starts the C++ engine, then
   `port.CalcPort(path, f)` gives voltages/currents in the frequency domain:
   `S11 = uf_ref/uf_inc`, `Zin = uf_tot/if_tot`.

## Running it

Prerequisite: openEMS 0.37 + CSXCAD built in `~/opt/openEMS`, with its own venv
`~/opt/openEMS/venv` (Python 3.12, numpy, h5py, matplotlib).

### From the Terminal (from the repo root)

```bash
source ~/opt/openEMS/venv/bin/activate

python antenna/openems/cp_patch_24ghz.py --preview    # 1) check geometry + mesh (seconds)
python antenna/openems/cp_patch_24ghz.py              # 2) full FDTD run + plots (minutes)
python antenna/openems/cp_patch_24ghz.py --postproc   # 3) re-plot only, no re-simulation
```

### From Spyder 6 (standalone app)

1. *Preferences → Python interpreter → Use the following interpreter* →
   `~/opt/openEMS/venv/bin/python` (already done on this machine).
2. Open `antenna/openems/cp_patch_24ghz.py`.
3. Set `RUN_MODE = 'preview'` at the top, press **F5**, and look at the mesh plot.
4. Set `RUN_MODE = 'full'`, press **F5**. The FDTD progress prints in the console;
   plots appear in the *Plots* pane and are saved to disk.
5. Changed only a plot? `RUN_MODE = 'postproc'` re-uses the simulation data.

Raw FDTD data goes to `~/openEMS_sims/cp_patch_24ghz/` (hundreds of MB, outside git);
plots and the summary go to `results/antenna/cp_patch/`.

## Reading the results

| Plot | What "good" looks like |
|------|------------------------|
| `geometry_mesh.png` | truncated corners on one diagonal, feed dot on the x-axis, dense mesh over the patch |
| `s11.png` | dip below −10 dB inside the green ISM band; a single-feed CP patch often shows a **double dip** or a flattened dip (two modes) |
| `zin.png` | a small loop/kink on the Smith chart near the centre; that loop is the CP signature |
| `axial_ratio.png` | AR minimum (ideally < 1 dB) near 24.125 GHz, AR < 3 dB over ~100 MHz; co-pol gain ≈ 5–7 dBic |
| `pattern.png` | broad broadside beam (HPBW ≈ 80–100°), cross-pol (the other sense) ≥ 15 dB down at broadside |

## Tuning loop (what to change when)

| Symptom | Knob in the script |
|---------|--------------------|
| AR minimum and S11 dip both shifted in frequency | `PATCH_L` (≈ −1 % length → +1 % frequency) |
| AR minimum is high (> 3 dB) or S11 shows two separate dips | `CORNER_CUT` (bigger cut → more mode split) |
| S11 dip at right frequency but shallow (Zin ≠ 50 Ω) | `FEED_OFFSET` (closer to the edge → higher R) |
| Wrong sense of rotation (LHCP instead of RHCP) | `CUT_DIAGONAL = -1` |
| Want realistic efficiency/gain | `USE_COPPER_LOSS = True` |

Typical loop: tune `PATCH_L` for frequency, then `CORNER_CUT` for minimum AR, then
`FEED_OFFSET` for match, then repeat once. Each run takes a few minutes.

## Assumptions and limits

- The lumped port is an ideal probe; the real board feeds the patch through a
  GCPW → microstrip line (inset or λ/4 transformer). That transition is the next model.
- Starting dimensions come from the transmission-line/cavity model (see the docstring in
  the script); they are first guesses meant to be tuned, not final values.
- A single element on 0.168 mm RO4350B is narrowband by physics (~1 % S11, ~0.4 % AR).
  The array recovers the full ISM band with **sequential rotation**.
- 3-D geometry viewing needs AppCSXCAD (GUI build, not done yet); the model is exported as
  `~/openEMS_sims/cp_patch_24ghz/cp_patch.xml` for when it is available.
