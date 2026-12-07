# -*- coding: utf-8 -*-
"""Port equivalent circuit of the series-ring feed of one 2x2 sub-array (design v2b).

Section impedances / lengths are read from the circuit model data used by the yield and
loss analyses (results/antenna/yield/mc_inputs.npz, sub-array TR of the 4x4); electrical
lengths are computed at 24.125 GHz with the Hammerstad-Jensen eps_eff. Port 1 is the
sub-array input, ports 2..5 the four patch ports in ring order.

    python results/antenna/story/make_ring_circuit.py   ->  ring_feed_circuit.png
"""
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle, Circle, FancyBboxPatch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'antenna', 'yield'))
import yield_montecarlo as M  # noqa: E402

TAPS = ('BL', 'TL', 'TR', 'BR')          # internal names, ring order -> ports 2..5


def tl(ax, x0, y0, x1, y1, z, length, theta, extra='', vertical=False):
    """Transmission-line section drawn as a box between two terminals."""
    if vertical:
        xm, h = x0, 0.42
        ax.plot([x0, x0], [y0, y0 - 0.25], 'k', lw=1.4)
        ax.plot([x0, x0], [y1 + 0.25, y1], 'k', lw=1.4)
        ax.add_patch(Rectangle((xm - h / 2, y1 + 0.25), h, y0 - y1 - 0.5, fc='#e8eef7', ec='k', lw=1.2))
        ax.text(xm + 0.32, (y0 + y1) / 2, '%.1f Ω\n%.2f mm\n%.0f°%s' % (z, length, theta, extra),
                va='center', ha='left', fontsize=8)
    else:
        ax.plot([x0, x0 + 0.2], [y0, y0], 'k', lw=1.4)
        ax.plot([x1 - 0.2, x1], [y0, y0], 'k', lw=1.4)
        ax.add_patch(Rectangle((x0 + 0.2, y0 - 0.2), x1 - x0 - 0.4, 0.4, fc='#e8eef7', ec='k', lw=1.2))
        ax.text((x0 + x1) / 2, y0 + 0.3, '%.1f Ω, %.2f mm' % (z, length), ha='center', fontsize=8)
        ax.text((x0 + x1) / 2, y0 - 0.5, '%.0f°%s' % (theta, extra), ha='center', fontsize=8)


def main():
    D = M.Data()
    f0 = M.F0
    lam = M.C0 / f0 * 1e3

    def sec(name):
        w, l, z = D.sec['TR.' + name]
        th = 360 * l * np.sqrt(M.msl_eps_eff(w, M.NOM['h'], M.NOM['eps_r'])) / lam
        return float(z), float(l), float(th)

    zact = json.load(open(os.path.join(REPO, 'results', 'antenna', 'feed', 'patch_ports',
                                       'summary.json')))['Zact_with_ring_f0']
    za = [zact[k] for k in sorted(zact)]                 # P2..P5 in ring order

    fig, ax = plt.subplots(figsize=(15, 7.6))
    ax.set_xlim(-0.6, 17.4)
    ax.set_ylim(-4.4, 5.6)
    ax.axis('off')
    yb = 3.6
    # port 1
    ax.add_patch(Circle((0, yb), 0.32, fc='#ffd9a0', ec='k'))
    ax.text(0, yb, '1', ha='center', va='center', fontsize=11, weight='bold')
    ax.text(0, yb + 0.55, 'port 1\nsub-array input\n50 Ω', ha='center', fontsize=8)
    z, l, th = sec('input_50')
    tl(ax, 0.32, yb, 2.9, yb, z, l, th)
    z, l, th = sec('input_q')
    tl(ax, 2.9, yb, 5.0, yb, z, l, th, ' (λ/4)')
    nodes = [5.0, 8.3, 11.6, 14.9]
    ph_ideal = (0, -90, -180, -270)
    for k in range(4):
        x = nodes[k]
        ax.plot(x, yb, 'ko', ms=6)
        ax.text(x, yb + 0.45, 'node %d' % (k + 1), ha='center', fontsize=8, color='0.3')
        if k < 3:
            z, l, th = sec('ring%d' % (k + 1))
            tl(ax, x, yb, nodes[k + 1], yb, z, l, th, ' + 9° junction')
        # tap branch down to port k+2
        y = yb
        names = ([TAPS[k] + '_tapq'] if k < 3 else []) + [TAPS[k] + '_50']
        ys = [yb, 1.3, -1.0] if k < 3 else [yb, -1.0]
        for i, n in enumerate(names):
            z, l, th = sec(n)
            tl(ax, x, ys[i], x, ys[i + 1], z, l, th, ' (λ/4)' if n.endswith('tapq') else '',
               vertical=True)
            y = ys[i + 1]
        # port and patch load (94-ohm transformer + patch)
        ax.add_patch(Circle((x, -1.32), 0.32, fc='#ffd9a0', ec='k'))
        ax.text(x, -1.32, str(k + 2), ha='center', va='center', fontsize=11, weight='bold')
        ax.text(x - 0.45, -1.32, 'port %d' % (k + 2), ha='right', va='center', fontsize=8)
        ax.plot([x, x], [-1.64, -2.05], 'k', lw=1.4)
        ax.add_patch(FancyBboxPatch((x - 1.2, -3.75), 2.4, 1.7, boxstyle='round,pad=0.05',
                                    fc='#f4e3c0', ec='k', lw=1.0, ls='--'))
        zr, zi = za[k]
        ax.text(x, -2.9, '94 Ω × 2.24 mm\nλ/4 transformer\n+ CP patch %d\n'
                         'Z_act = %.0f%+.0fj Ω' % (k + 1, zr, zi),
                ha='center', va='center', fontsize=8)
        ax.text(x, -4.15, 'rotation %d°, feed phase %d°' % (ph_ideal[k], ph_ideal[k]),
                ha='center', fontsize=8, color='C3')
    ax.text(16.9, yb, 'ring end\n= tap of\nport 5', ha='center', va='center', fontsize=8, color='0.3')
    ax.set_title('Equivalent circuit of the series-ring feed of one 2x2 sequential-rotation sub-array '
                 '(design v2b, 24.125 GHz)\nmicrostrip sections on RO4350B 0.168 mm; ports 2–5 load '
                 'the ring with the active impedance of the coupled patches', fontsize=11)
    fig.tight_layout()
    out = os.path.join(HERE, 'ring_feed_circuit.png')
    fig.savefig(out, dpi=150)
    print(out)


if __name__ == '__main__':
    main()
