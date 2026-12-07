# -*- coding: utf-8 -*-
"""
2x2 sequential-rotation CP sub-array at 24 GHz — full-wave openEMS run
======================================================================

Same geometry as sr_subarray_24ghz.py (d = 7.5 mm, edge-fed patches L 3.117 /
cut 0.27 with 94 Ω × 2.24 mm transformers, 70.7 Ω arm Ts at A/B, tuned
33 Ω × 1.95 mm T at M), now simulated with one 50 Ω MSL input port.

    python antenna/openems/sr_subarray_openems.py --preview    # geometry + mesh only
    python antenna/openems/sr_subarray_openems.py              # FDTD + post-processing
    python antenna/openems/sr_subarray_openems.py --postproc   # re-plot, no new FDTD
    python antenna/openems/sr_subarray_openems.py --feed ring  # series-ring feed instead
    python antenna/openems/sr_subarray_openems.py --feed ring4x4   # full 4x4 (long run)

Two feeds, same patches and spacing, so they can be compared directly:
  corporate : T at M + T at A/B, meander on one stem (patchsim/sr_subarray.py)
  ring      : open series ring around the centre, λg/4 between taps
              (patchsim/ring_subarray.py)

What to look for: |S11| < -10 dB over 24.00–24.25 GHz, broadside AR < 3 dB over
the band (wider than the single patch: that is the point of sequential
rotation), LHCP gain ≈ 6 + 6 − feed loss ≈ 11 dBic, XPD and the SR cross-pol
lobes in the diagonal cuts. Radiation efficiency is valid here (nothing
crosses the NF2FF box).

Outputs: results/antenna/subarray_2x2[_ring][_tag]/ or array_4x4_ring[_tag]/ (geometry_mesh.png, s11.png, zin.png,
axial_ratio.png, pattern.png, subarray_s11.s1p, summary.json)
"""
import argparse
import json
import os
import sys

import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patchsim.sr_subarray import SRSubArray  # noqa: E402
from patchsim.ring_subarray import RingSRSubArray  # noqa: E402
from patchsim.ring_array4x4 import RingArray4x4  # noqa: E402
from patchsim.sr_model import SRSubArrayModel  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
FEEDS = {'corporate': SRSubArray, 'ring': RingSRSubArray, 'ring4x4': RingArray4x4}


def main(mode='full', d=7.5, feed='corporate', show=True, tag='', fields=False, **geom):
    # the corporate run keeps its original folders so earlier results stay valid
    sub = ('' if feed == 'corporate' else '_' + feed) + ('_' + tag if tag else '')
    base = 'array_4x4' if feed == 'ring4x4' else 'subarray_2x2'
    if feed == 'ring4x4':
        sub = '_ring' + ('_' + tag if tag else '')
    OUT_DIR = os.path.join(REPO_ROOT, 'results', 'antenna', base + sub)
    SIM_PATH = os.path.join(os.path.expanduser('~'), 'openEMS_sims', base + sub)
    os.makedirs(OUT_DIR, exist_ok=True)
    geom = {k: v for k, v in geom.items() if v is not None}
    if feed == 'ring4x4':    # input-section knobs apply to the sub-arrays' inputs
        geom = {'L': geom.get('L', 3.117),
                'sub_kw': {k: geom[k] for k in ('z_in', 'len_in') if k in geom}}
    sr = FEEDS[feed](d=d, **geom).build(verbose=True)
    model = SRSubArrayModel(sr, sim_path=SIM_PATH,
                            min_cell=0.02 if feed == 'corporate' else 0.03,
                            dump_fields=fields).build()
    model.plot_geometry(os.path.join(OUT_DIR, 'geometry_mesh.png'))
    if mode == 'preview':
        if show:
            plt.show()
        return None
    if mode == 'full':
        model.run()

    f0 = model.cfg.f0
    title = '%s (%s feed), d = %.2f mm, RO4350B 0.168 mm' % (
        '4x4 array' if feed == 'ring4x4' else '2x2 SR sub-array', feed, d)
    s11 = model.s11()
    s11.to_touchstone(os.path.join(OUT_DIR, 'subarray_s11.s1p'), title)
    s11.plot(title=title).figure.savefig(os.path.join(OUT_DIR, 's11.png'), dpi=150)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5), num='Zin', clear=True,
                                   gridspec_kw={'width_ratios': [1.4, 1]})
    s11.plot_zin(ax1)
    s11.plot_smith(ax2)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, 'zin.png'), dpi=150)

    ar = model.axial_ratio(s11)
    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(7, 6.5), num='Axial ratio',
                                   clear=True)
    ar.plot(ax1, label='AR @ broadside', color='k')
    ar.plot_gain(ax2)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, 'axial_ratio.png'), dpi=150)

    pat = model.pattern(s11, phi=(0.0, 45.0, 90.0, 135.0))
    axes = pat.plot()
    axes[0].figure.tight_layout()
    axes[0].figure.savefig(os.path.join(OUT_DIR, 'pattern.png'), dpi=150)

    summary = {'S11': s11.summary(f0), 'axial_ratio': ar.summary(f0),
               'pattern': pat.summary(), 'parameters': model.parameters()}
    with open(os.path.join(OUT_DIR, 'summary.json'), 'w') as fh:
        json.dump(summary, fh, indent=2, default=float)
    print('\n================ 2x2 SR sub-array summary ================')
    for group in ('S11', 'axial_ratio', 'pattern'):
        for k, v in summary[group].items():
            print('%-30s %s' % (k, v))
    print('Results in', OUT_DIR)
    if show:
        plt.show()
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='2x2 SR CP sub-array @ 24 GHz (openEMS)')
    ap.add_argument('--d', type=float, default=7.5, help='element spacing, mm')
    ap.add_argument('--feed', choices=sorted(FEEDS), default='corporate')
    ap.add_argument('--L', type=float, default=None, help='patch side, mm (default 3.117)')
    ap.add_argument('--zin', type=float, default=None,
                    help='ring only: input section impedance, ohm (default from ring_impedances)')
    ap.add_argument('--lin', type=float, default=None, help='ring only: input section length, mm')
    ap.add_argument('--fields', action='store_true',
                    help='dump E (substrate, air) and J (copper) planes at 24.0/24.125/24.25 GHz')
    ap.add_argument('--tag', default='', help='suffix for the output/sim folders of a variant')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--preview', action='store_true', help='geometry + mesh only')
    g.add_argument('--postproc', action='store_true', help='skip FDTD, re-plot')
    a = ap.parse_args()
    geom = {'L': a.L}
    if a.feed in ('ring', 'ring4x4'):
        geom.update(z_in=a.zin, len_in=a.lin)
    main('preview' if a.preview else 'postproc' if a.postproc else 'full', a.d, a.feed,
         tag=a.tag, fields=a.fields, **geom)
