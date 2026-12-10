# -*- coding: utf-8 -*-
"""
Edge-fed CP patch at 24 GHz: the tuned single patch fed by a real microstrip line
=================================================================================

Step 2 of the antenna flow. The probe-fed patch (cp_patch_24ghz.py) used an ideal
lumped port; the PCB will feed each element with a microstrip line entering the
patch edge. This script models that feed and is used in two stages:

Stage A: measure the edge impedance (no transformer)
    A 50 Ω line touches the +x edge of the patch; the reference plane is
    de-embedded to the patch edge, so ``zin.png`` shows Z_edge(f) directly.
        python antenna/openems/edge_fed_patch_24ghz.py

Stage B: match it (quarter-wave transformer)
    Z_t ≈ sqrt(R_edge · 50) at the CP frequency (where the AR is minimal),
    length ≈ λg/4 (computed automatically unless --lt is given).
        python antenna/openems/edge_fed_patch_24ghz.py --zt 85
        python antenna/openems/edge_fed_patch_24ghz.py --zt 85 --lt 1.80 --L 3.12 --cut 0.30

Every run appends one line to antenna/openems/edge_feed_log.csv and writes plots
to results/antenna/edge_fed_patch/<tag>/. ``--preview`` only builds and plots the
geometry/mesh; ``--postproc`` re-plots an existing run.

Notes / assumptions
* Patch starts from the probe-fed optimum (L = 3.124, cut = 0.30 mm). The edge
  feed loads the two modes differently, so L and cut usually need a small re-tune.
* Line widths come from Hammerstad-Jensen (quasi-static); a line narrower than
  0.10 mm (fab limit) is flagged.
* The feed line runs into the PML so it is reflection-free; the substrate is
  therefore extended on the +x side.
"""
import argparse
import csv
import json
import os
import sys

import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patchsim import CPPatch, Substrate, SimSettings, MicrostripFeed, EdgeFedPatchModel  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'edge_feed_log.csv')


def run(L=3.124, cut=0.30, zt=None, lt=None, mode='full', size=14.0):
    tag = 'L%.3f_c%.2f_%s' % (L, cut, 'edge' if zt is None else
                              'zt%g_lt%s' % (zt, 'auto' if lt is None else '%.2f' % lt))
    out = os.path.join(REPO_ROOT, 'results', 'antenna', 'edge_fed_patch', tag)
    sim = os.path.join(os.path.expanduser('~'), 'openEMS_sims', 'edge_fed', tag)
    os.makedirs(out, exist_ok=True)

    model = EdgeFedPatchModel(CPPatch(L=L, cut=cut, diagonal=+1),
                              Substrate(size=size),
                              SimSettings(),
                              sim,
                              feed=MicrostripFeed(z_line=50.0, z_t=zt, len_t=lt))
    model.build()
    model.plot_geometry(os.path.join(out, 'geometry_mesh.png'))
    if mode == 'preview':
        return None
    if mode == 'full':
        model.run()

    f0 = model.cfg.f0
    s11 = model.s11()
    s11.to_touchstone(os.path.join(out, 's11.s1p'), 'edge-fed CP patch ' + tag)
    ref = 'patch edge' if zt is None else 'transformer input'
    s11.plot(title='Edge-fed CP patch, S11 at %s (%s)' % (ref, tag)).figure.savefig(
        os.path.join(out, 's11.png'), dpi=150)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5), num='Zin', clear=True,
                                   gridspec_kw={'width_ratios': [1.4, 1]})
    s11.plot_zin(ax1)
    ax1.set_title('Input impedance at the %s' % ref)
    s11.plot_smith(ax2)
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'zin.png'), dpi=150)

    ar = model.axial_ratio(s11)
    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(7, 6.5), num='AR', clear=True)
    ar.plot(ax1, label='AR @ broadside', color='k')
    ar.plot_gain(ax2)
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'axial_ratio.png'), dpi=150)

    pat = model.pattern(s11)
    axes = pat.plot()
    axes[0].figure.tight_layout()
    axes[0].figure.savefig(os.path.join(out, 'pattern.png'), dpi=150)

    # impedance at the CP point (AR minimum) — what a transformer has to match
    f_cp = ar.summary(f0)['f_AR_min_GHz'] * 1e9
    z_cp = s11.at(f_cp, 'zin')
    summary = {'tag': tag, 'S11': s11.summary(f0), 'axial_ratio': ar.summary(f0),
               'pattern': pat.summary(), 'Zin_at_AR_min_ohm': [z_cp.real, z_cp.imag],
               'parameters': model.parameters()}
    with open(os.path.join(out, 'summary.json'), 'w') as fh:
        json.dump(summary, fh, indent=2, default=float)

    row = {'L': L, 'cut': cut, 'zt': zt, 'lt': model.feed.len_t,
           'w_t': model.feed.widths.get('transformer'),
           'S11_24.000': summary['S11']['S11_dB_at_24.000GHz'],
           'S11_24.125': summary['S11']['S11_dB_at_24.125GHz'],
           'S11_24.250': summary['S11']['S11_dB_at_24.250GHz'],
           'Zin_f0': '%.1f%+.1fj' % tuple(summary['S11']['Zin_at_F0_ohm']),
           'Zin_ARmin': '%.1f%+.1fj' % (z_cp.real, z_cp.imag),
           'AR_min': summary['axial_ratio']['AR_min_dB'],
           'f_AR_min': summary['axial_ratio']['f_AR_min_GHz'],
           'AR_3dB_band': summary['axial_ratio']['BW_AR_3dB_GHz'],
           'gain_dBic': summary['pattern']['co_pol_gain_broadside_dBic'],
           'sense': summary['axial_ratio']['polarization_sense']}
    new = not os.path.exists(LOG)
    with open(LOG, 'a', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)

    print('\n=========== %s ===========' % tag)
    for k, v in row.items():
        print('%-12s %s' % (k, v))
    print('Results in', out)
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Edge-fed CP patch @ 24 GHz (openEMS)')
    ap.add_argument('--L', type=float, default=3.124, help='patch side, mm')
    ap.add_argument('--cut', type=float, default=0.30, help='corner cut, mm')
    ap.add_argument('--zt', type=float, default=None, help='λ/4 transformer impedance, Ω')
    ap.add_argument('--lt', type=float, default=None, help='transformer length, mm')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--preview', action='store_true')
    g.add_argument('--postproc', action='store_true')
    a, _ = ap.parse_known_args()
    run(a.L, a.cut, a.zt, a.lt, 'preview' if a.preview else 'postproc' if a.postproc else 'full')
