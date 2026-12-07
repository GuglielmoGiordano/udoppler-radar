# -*- coding: utf-8 -*-
"""Design evolution of the 2x2 sequential-rotation sub-array, read from the full-wave
summary.json of every iteration (results/antenna/<run>/summary.json).

    python results/antenna/story/make_evolution.py   ->  design_evolution.png
"""
import json
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
RUNS = [  # folder, label
    ('subarray_2x2', '1. corporate\nT-junctions'),
    ('subarray_2x2_ring', '2. series ring\n(straight)'),
    ('subarray_2x2_ring_arcs', '3. curved\nrouting'),
    ('subarray_2x2_ring_r105', '4. ring shortened\n(junction phase)'),
    ('subarray_2x2_ring_zact', '5. taps for active\nZ (mesh bug)'),
    ('subarray_2x2_ring_zact2', '6. v2: calibrated\ncircuit (frozen)'),
]


def main():
    rows = []
    for folder, lab in RUNS:
        d = json.load(open(os.path.join(ROOT, folder, 'summary.json')))
        rows.append(dict(label=lab,
                         s11=d['S11']['S11_dB_at_24.125GHz'],
                         ar=d['axial_ratio']['AR_at_F0_dB'],
                         xpd=d['pattern']['XPD_broadside_dB'],
                         g=d['pattern']['co_pol_gain_broadside_dBic']))
    x = range(len(rows))
    fig, ax = plt.subplots(1, 4, figsize=(16, 4.4))
    spec = (('s11', 'S11 at 24.125 GHz (dB)', -10, 'C0'),
            ('ar', 'Axial ratio at 24.125 GHz (dB)', 3, 'C3'),
            ('xpd', 'XPD at broadside (dB)', None, 'C2'),
            ('g', 'Realized co-pol gain (dBic)', None, 'C1'))
    for axi, (k, title, lim, c) in zip(ax, spec):
        y = [r[k] for r in rows]
        axi.plot(x, y, 'o-', color=c, lw=2, ms=7)
        axi.plot(len(rows) - 1, y[-1], 'o', ms=13, mfc='none', mec='k')
        for xi, yi in zip(x, y):
            axi.annotate('%.2f' % yi if k == 'ar' else '%.1f' % yi, (xi, yi), xytext=(0, 8),
                         textcoords='offset points', ha='center', fontsize=8)
        if lim is not None:
            axi.axhline(lim, color='0.4', ls=':', lw=1)
        axi.set_title(title, fontsize=10)
        axi.set_xticks(list(x))
        axi.set_xticklabels([r['label'] for r in rows], rotation=35, ha='right', fontsize=7)
        axi.grid(alpha=.3)
    ax[0].invert_yaxis()
    ax[0].set_ylim(-9, -16)
    ax[1].set_ylim(0, 2.4)
    fig.suptitle('2x2 sequential-rotation sub-array: full-wave (openEMS) results of each design '
                 'iteration (circled = frozen design)', fontsize=11)
    fig.tight_layout()
    out = os.path.join(HERE, 'design_evolution.png')
    fig.savefig(out, dpi=150)
    print(out)


if __name__ == '__main__':
    main()
