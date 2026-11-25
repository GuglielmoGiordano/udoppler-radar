# -*- coding: utf-8 -*-
"""
Single circularly polarized (CP) microstrip patch at 24 GHz — openEMS FDTD
==========================================================================

Part of the µDoppler-Radar project (24 GHz FMCW anti-drone radar). Step 1 of the
antenna flow: characterize ONE CP element before building the array.

This file is only the *recipe*. The work is done by the classes in ``patchsim/``:

    CPPatch, Substrate      geometry (what to build)
    SimSettings             excitation, mesh, stop criteria (how to simulate)
    PatchModel              builds / runs openEMS
    S11Result               |S11|, Zin, Smith chart, -10 dB band, Touchstone
    AxialRatioResult        broadside AR and RHCP/LHCP gain vs frequency
    PatternResult           gain cuts (total/RHCP/LHCP), HPBW, XPD

Outputs (``results/antenna/cp_patch/``): geometry_mesh.png, s11.png, zin.png,
axial_ratio.png, pattern.png, cp_patch_s11.s1p, summary.json

How to run (venv: ~/opt/openEMS/venv)
-------------------------------------
Terminal, from the repo root::

    source ~/opt/openEMS/venv/bin/activate
    python antenna/openems/cp_patch_24ghz.py --preview    # geometry + mesh only
    python antenna/openems/cp_patch_24ghz.py              # FDTD + post-processing
    python antenna/openems/cp_patch_24ghz.py --postproc   # re-plot, no new FDTD

Spyder 6: open this file, set RUN_MODE below, press F5.

Assumptions (TUNE): patch side 3.22 mm, corner cut 0.35 mm, feed 0.40 mm off
centre, ideal lumped probe, PEC conductors. See patchsim/geometry.py and
the README for where they come from and how to tune them.
"""
import argparse
import json
import os
import sys

import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # find patchsim/
from patchsim import CPPatch, Substrate, SimSettings, PatchModel  # noqa: E402

# 'full' | 'preview' | 'postproc'
RUN_MODE = 'full'

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUT_DIR = os.path.join(REPO_ROOT, 'results', 'antenna', 'cp_patch')
SIM_PATH = os.path.join(os.path.expanduser('~'), 'openEMS_sims', 'cp_patch_24ghz')

# ---- design (edit here) -------------------------------------------------------
PATCH = CPPatch(L=3.22, cut=0.35, diagonal=+1, feed_offset=0.40, feed_R=50.0)
SUBSTRATE = Substrate(eps_r=3.66, tan_d=0.0037, h=0.168, size=12.0, name='RO4350B')
SETTINGS = SimSettings(f0=24.125e9, fc=4e9, patch_res=0.05, copper_loss=False)


def main(mode=RUN_MODE):
    os.makedirs(OUT_DIR, exist_ok=True)
    model = PatchModel(PATCH, SUBSTRATE, SETTINGS, SIM_PATH).build()
    model.plot_geometry(os.path.join(OUT_DIR, 'geometry_mesh.png'))
    if mode == 'preview':
        plt.show()
        return None
    if mode == 'full':
        model.run()

    f0 = SETTINGS.f0
    title = 'Single CP patch on %s (h = %.3f mm)' % (SUBSTRATE.name, SUBSTRATE.h)

    # 1) match --------------------------------------------------------------------
    s11 = model.s11()
    s11.to_touchstone(os.path.join(OUT_DIR, 'cp_patch_s11.s1p'), title)
    s11.plot(title=title).figure.savefig(os.path.join(OUT_DIR, 's11.png'), dpi=150)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5), num='Zin',
                                   gridspec_kw={'width_ratios': [1.4, 1]})
    s11.plot_zin(ax1)
    s11.plot_smith(ax2)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, 'zin.png'), dpi=150)

    # 2) polarization ----------------------------------------------------------------
    ar = model.axial_ratio(s11)
    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(7, 6.5), num='Axial ratio')
    ar.plot(ax1, label='AR @ broadside', color='k')
    ar.plot_gain(ax2)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, 'axial_ratio.png'), dpi=150)

    # 3) radiation pattern -----------------------------------------------------------
    pat = model.pattern(s11)
    axes = pat.plot()
    axes[0].figure.tight_layout()
    axes[0].figure.savefig(os.path.join(OUT_DIR, 'pattern.png'), dpi=150)

    # summary -------------------------------------------------------------------------
    summary = {'S11': s11.summary(f0), 'axial_ratio': ar.summary(f0),
               'pattern': pat.summary(), 'parameters': model.parameters()}
    with open(os.path.join(OUT_DIR, 'summary.json'), 'w') as fh:
        json.dump(summary, fh, indent=2)
    print('\n================ CP patch summary ================')
    for group in ('S11', 'axial_ratio', 'pattern'):
        for k, v in summary[group].items():
            print('%-30s %s' % (k, v))
    print('Results in', OUT_DIR)
    plt.show()
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Single CP patch @ 24 GHz (openEMS)')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--preview', action='store_true', help='geometry + mesh only')
    g.add_argument('--postproc', action='store_true', help='skip FDTD, re-plot')
    args, _ = ap.parse_known_args()          # tolerate extra args injected by IDEs
    main('preview' if args.preview else 'postproc' if args.postproc else RUN_MODE)
