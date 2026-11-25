# openEMS models — 24 GHz CP patch antenna

Full-wave FDTD models of the radar antenna, written in Python for
[openEMS](https://openems.de) (open-source EC-FDTD solver, CSXCAD geometry).
They replace a commercial solver (CST/FEKO) so that every result in this repo can be
reproduced by anyone with free tools.

| Script | What it models | Outputs (`results/antenna/…`) |
|--------|----------------|-------------------------------|
| [`cp_patch_24ghz.py`](cp_patch_24ghz.py) | single corner-truncated CP patch, RO4350B 0.168 mm, 50 Ω lumped feed | S11, Zin + Smith, axial ratio vs f, RHCP/LHCP gain, pattern cuts, `.s1p`, `summary.json` |

## Code structure (`patchsim/` package)

The runner script only sets the design and calls the classes, so the same building
blocks are reused for the array, the feed and the Tx/Rx isolation models.

| Module | Class | Role |
|--------|-------|------|
| `geometry.py` | `Substrate`, `CPPatch` | what to build (pure geometry, no solver needed) |
| `model.py` | `SimSettings`, `PatchModel` | how to simulate: build, mesh, run openEMS, return results |
| `results.py` | `S11Result` | \|S11\|, Zin, Smith chart, −10 dB band, Touchstone export |
| `results.py` | `AxialRatioResult` | AR, RHCP/LHCP and realized gain vs frequency in one direction |
| `results.py` | `PatternResult` | gain cuts (total/RHCP/LHCP), HPBW, cross-pol discrimination |

Result classes hold plain numpy arrays, so a CST export or a measurement can be loaded
into the same class and over-plotted (`s11_a.plot(ax); s11_b.plot(ax)`).

Interactive use (e.g. a parameter sweep in the Spyder console):

```python
import os
from patchsim import CPPatch, PatchModel

ax = None
for cut in (0.30, 0.35, 0.40):
    path = os.path.expanduser(f'~/openEMS_sims/cut_{cut}')
    m = PatchModel(CPPatch(cut=cut), sim_path=path).build()
    m.run()
    ax = m.s11().plot(ax, label=f'cut = {cut} mm')
```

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
| AR minimum and S11 dip both shifted in frequency | `CPPatch(L=…)` (≈ −1 % length → +1 % frequency) |
| AR minimum is high (> 3 dB) or S11 shows two separate dips | `CPPatch(cut=…)` (bigger cut → more mode split) |
| S11 dip at right frequency but shallow (Zin ≠ 50 Ω) | `CPPatch(feed_offset=…)` (closer to the edge → higher R) |
| Wrong sense of rotation (LHCP instead of RHCP) | `diagonal=-1` |
| Want realistic efficiency/gain | `SimSettings(copper_loss=True)` |

Typical loop: tune `L` for frequency, then `cut` for minimum AR, then
`feed_offset` for match, then repeat once. Each run takes a few minutes.

## Assumptions and limits

- The lumped port is an ideal probe; the real board feeds the patch through a
  GCPW → microstrip line (inset or λ/4 transformer). That transition is the next model.
- Starting dimensions come from the transmission-line/cavity model (see the docstring in
  the script); they are first guesses meant to be tuned, not final values.
- A single element on 0.168 mm RO4350B is narrowband by physics (~1 % S11, ~0.4 % AR).
  The array recovers the full ISM band with **sequential rotation**.
- 3-D geometry viewing needs AppCSXCAD (GUI build, not done yet); the model is exported as
  `~/openEMS_sims/cp_patch_24ghz/model.xml` for when it is available.

## Step 2: edge-fed patch (real microstrip feed)

[`edge_fed_patch_24ghz.py`](edge_fed_patch_24ghz.py) uses `EdgeFedPatchModel` and
`MicrostripFeed` (Hammerstad-Jensen line synthesis) to feed the tuned patch with a
microstrip line entering the +x edge. The line runs into the PML, and the MSL port's
reference plane is de-embedded to the patch edge (or to the transformer input).

```bash
python antenna/openems/edge_fed_patch_24ghz.py                 # A: measure Z_edge
python antenna/openems/edge_fed_patch_24ghz.py --zt 85         # B: λ/4 transformer
python antenna/openems/edge_fed_patch_24ghz.py --zt 85 --lt 1.8 --L 3.12 --cut 0.30
```

Each run logs one row to `edge_feed_log.csv` and writes plots to
`results/antenna/edge_fed_patch/<tag>/`. Microstrip widths on RO4350B 0.168 mm:
50 Ω ≈ 0.37 mm, 70.7 Ω ≈ 0.20 mm, 85 Ω ≈ 0.14 mm, 100 Ω ≈ 0.09 mm (below the
0.10 mm fab limit, so it is flagged).
