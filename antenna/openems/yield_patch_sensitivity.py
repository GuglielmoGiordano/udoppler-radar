# -*- coding: utf-8 -*-
"""
Yield analysis, step 2: fabrication-tolerance sensitivity of the edge-fed CP patch
==================================================================================

One-at-a-time +/- runs of the final edge-fed element (the one used in the arrays)
around the nominal design, with Multi-CB / Rogers tolerances:

    Dk        3.66 +/- 0.05          (RO4350B design Dk)
    h         0.168 +/- 0.018 mm     (6.6 mil +/- 0.7 mil)
    etch      +/- 20 um on every copper dimension (patch side, line widths),
              i.e. every edge moves by e = +/- 10 um; the corner-cut legs follow
              geometrically (dcut = -(2 - sqrt 2) e) and the transformer gets 2e longer
    copper    one nominal run with lossy 35 um copper sheets instead of PEC

Only the *physical* parameter changes: line widths and lengths stay as drawn
(computed once for the nominal Dk/h), as on a real board.

Nominal element: L = 3.108 mm (array value; the stand-alone tuned patch has 3.117),
cut = 0.27 mm, 94 ohm x 2.24 mm quarter-wave transformer, 50 ohm line, RO4350B 0.168 mm.

The NF2FF box records in the frequency domain only (the 61 AR frequencies + f0), so
each run needs a few tens of MB instead of ~1.5 GB of time-domain dumps.

    python antenna/openems/yield_patch_sensitivity.py --list
    python antenna/openems/yield_patch_sensitivity.py --preview nominal
    python antenna/openems/yield_patch_sensitivity.py            # all runs, in order
    python antenna/openems/yield_patch_sensitivity.py dk+ dk-    # selected runs
    python antenna/openems/yield_patch_sensitivity.py --postproc # re-read finished runs

Outputs: results/antenna/yield/patch_sensitivity.csv, results/antenna/yield/patch/<run>/
Sims:    ~/openEMS_sims/yield_patch/<run>/
"""
import argparse
import copy
import csv
import json
import os
import sys
import time

import numpy as np
import matplotlib
matplotlib.use('Agg')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import openEMS as _openems_pkg  # noqa: E402
from patchsim import CPPatch, Substrate, SimSettings, MicrostripFeed, EdgeFedPatchModel  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUT_ROOT = os.path.join(REPO_ROOT, 'results', 'antenna', 'yield')
SIM_ROOT = os.path.join(os.path.expanduser('~'), 'openEMS_sims', 'yield_patch')
CSV_PATH = os.path.join(OUT_ROOT, 'patch_sensitivity.csv')

NOM = dict(L=3.108, cut=0.27, z_t=94.0, len_t=2.24, eps_r=3.66, h=0.168, size=14.0)
E_EDGE = 0.010            # mm, edge recession for a 20 um change of every dimension
RUNS = {                  # name: (description, perturbation)
    'nominal': ('nominal design', {}),
    'dk+':     ('Dk 3.71', {'eps_r': +0.05}),
    'dk-':     ('Dk 3.61', {'eps_r': -0.05}),
    'h+':      ('h 0.186 mm', {'h': +0.018}),
    'h-':      ('h 0.150 mm', {'h': -0.018}),
    'etch+':   ('over-etch: all copper dimensions -20 um', {'etch': +E_EDGE}),
    'etch-':   ('under-etch: all copper dimensions +20 um', {'etch': -E_EDGE}),
    'cu35':    ('35 um lossy copper (instead of PEC)', {'copper_loss': True}),
}
F0 = 24.125e9
AR_SPAN, AR_N = 0.75e9, 61
FD_FREQS = sorted(set(np.linspace(F0 - AR_SPAN, F0 + AR_SPAN, AR_N).tolist() + [F0]))


class _FDopenEMS(_openems_pkg.openEMS):
    """openEMS whose NF2FF box records only FD_FREQS (frequency-domain dumps)."""
    def CreateNF2FFBox(self, name='nf2ff', start=None, stop=None, **kw):
        kw.setdefault('frequency', FD_FREQS)
        return super().CreateNF2FFBox(name, start, stop, **kw)


class FixedFeed(MicrostripFeed):
    """Feed whose widths were fixed at drawing time (do not follow Dk/h changes)."""
    def __init__(self, widths, **kw):
        super().__init__(**kw)
        self._fixed = dict(widths)

    def resolve(self, h, eps_r, f0):
        self.widths = dict(self._fixed)
        return self


def nominal_widths():
    fd = MicrostripFeed(z_line=50.0, z_t=NOM['z_t'], len_t=NOM['len_t'])
    fd.resolve(NOM['h'], NOM['eps_r'], F0)
    return fd.widths


def build_model(name):
    desc, p = RUNS[name]
    e = p.get('etch', 0.0)
    widths = {k: w - 2 * e for k, w in nominal_widths().items()}
    patch = CPPatch(L=NOM['L'] - 2 * e, cut=NOM['cut'] - (2 - np.sqrt(2)) * e, diagonal=+1)
    sub = Substrate(eps_r=NOM['eps_r'] + p.get('eps_r', 0.0), h=NOM['h'] + p.get('h', 0.0),
                    size=NOM['size'])
    cfg = SimSettings(copper_loss=p.get('copper_loss', False))
    feed = FixedFeed(widths, z_line=50.0, z_t=NOM['z_t'], len_t=NOM['len_t'] + 2 * e)
    model = EdgeFedPatchModel(patch, sub, cfg, os.path.join(SIM_ROOT, name), feed=feed)
    orig = _openems_pkg.openEMS
    _openems_pkg.openEMS = _FDopenEMS      # build() does "from openEMS import openEMS"
    try:
        model.build()
    finally:
        _openems_pkg.openEMS = orig
    return model


def _band(f, ok, f_ref):
    """Contiguous band (GHz) around f_ref where ok is True, edges interpolated later."""
    i0 = int(np.argmin(abs(f - f_ref)))
    if not ok[i0]:
        return [float('nan'), float('nan')]
    lo = hi = i0
    while lo > 0 and ok[lo - 1]:
        lo -= 1
    while hi < len(f) - 1 and ok[hi + 1]:
        hi += 1
    return [f[lo] / 1e9, f[hi] / 1e9]


def postproc(name, model):
    out = os.path.join(OUT_ROOT, 'patch', name)
    os.makedirs(out, exist_ok=True)
    s11 = model.s11()
    s11.to_touchstone(os.path.join(out, 's11.s1p'), 'yield run %s' % name)
    ar = model.axial_ratio(s11, span=AR_SPAN, n=AR_N)
    pat = model.pattern(s11, freq=F0)
    s_sum, a_sum, p_sum = s11.summary(F0), ar.summary(F0), pat.summary()

    f, sdb = np.asarray(s11.f), 20 * np.log10(np.abs(s11.s11))
    fa, adb = np.asarray(ar.f), np.asarray(ar.ar_db)
    row = {'run': name, 'description': RUNS[name][0],
           'f_S11_min_GHz': f[np.argmin(sdb)] / 1e9, 'S11_min_dB': sdb.min()}
    for fx in (24.0e9, 24.125e9, 24.25e9):
        row['S11_%.3f_dB' % (fx / 1e9)] = float(np.interp(fx, f, sdb))
    bw = _band(f, sdb < -10, F0)
    row['S11_-10dB_lo_GHz'], row['S11_-10dB_hi_GHz'] = bw
    row['f_AR_min_GHz'], row['AR_min_dB'] = fa[np.argmin(adb)] / 1e9, adb.min()
    for fx in (24.0e9, 24.125e9, 24.25e9):
        row['AR_%.3f_dB' % (fx / 1e9)] = float(np.interp(fx, fa, adb))
    bw = _band(fa, adb < 3, F0)
    row['AR_3dB_lo_GHz'], row['AR_3dB_hi_GHz'] = bw
    row['gain_coPol_dBic'] = p_sum.get('co_pol_gain_broadside_dBic')
    row['directivity_dBi'] = p_sum.get('directivity_dBi')
    row['rad_eff'] = a_sum.get('radiation_efficiency_at_F0')
    row['sense'] = a_sum.get('polarization_sense')
    with open(os.path.join(out, 'summary.json'), 'w') as fh:
        json.dump({'row': row, 'S11': s_sum, 'axial_ratio': a_sum, 'pattern': p_sum,
                   'parameters': model.parameters()}, fh, indent=2, default=float)
    return row


def write_csv(rows):
    os.makedirs(OUT_ROOT, exist_ok=True)
    with open(CSV_PATH, 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    ap.add_argument('runs', nargs='*', help='run names (default: all, nominal first)')
    ap.add_argument('--list', action='store_true')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--preview', action='store_true')
    g.add_argument('--postproc', action='store_true')
    a = ap.parse_args()
    if a.list:
        for k, (d, p) in RUNS.items():
            print('%-8s %s %s' % (k, d, p))
        return
    names = a.runs or list(RUNS)
    rows = []
    for name in names:
        t0 = time.time()
        print('\n######## %s: %s ########' % (name, RUNS[name][0]), flush=True)
        model = build_model(name)
        if a.preview:
            os.makedirs(os.path.join(OUT_ROOT, 'patch'), exist_ok=True)
            model.plot_geometry(os.path.join(OUT_ROOT, 'patch', name + '_geometry.png'))
            continue
        if not a.postproc:
            model.run()
        if os.path.exists(os.path.join(model.sim_path, 'ABORT')):
            print('ABORT file found in %s: stopping the batch' % model.sim_path, flush=True)
            break
        row = postproc(name, model)
        row['runtime_s'] = round(time.time() - t0)
        rows.append(row)
        write_csv(rows)                     # after every run, so a crash keeps the table
        print(json.dumps(row, indent=1, default=float), flush=True)
    if rows:
        print('\nTable:', CSV_PATH)


if __name__ == '__main__':
    main()
