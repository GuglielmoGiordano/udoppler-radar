# -*- coding: utf-8 -*-
"""Port equivalent circuit of the series-ring feed of one 2x2 sub-array (design v2b),
drawn as a classic black-on-white transmission-line schematic.

Section impedances / lengths come from the circuit-model data used by the yield and loss
analyses (results/antenna/yield/mc_inputs.npz, one sub-array of the 4x4); electrical
lengths at 24.125 GHz from the Hammerstad-Jensen eps_eff. Port 1 = sub-array input,
ports 2..5 = the patch ports in ring order; each patch port is loaded by its active
impedance (94-ohm transformer + coupled patch, full-wave patch-ports run).

    python results/antenna/story/make_ring_circuit.py   ->  ring_feed_circuit.png
"""
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'antenna', 'yield'))
import yield_montecarlo as M  # noqa: E402

TAPS = ('BL', 'TL', 'TR', 'BR')          # internal section names in ring order (ports 2..5)
K = dict(color='k', lw=1.0)
FS = 10
plt.rcParams['font.family'] = 'serif'
plt.rcParams['mathtext.fontset'] = 'dejavuserif'


def line_h(ax, x0, x1, y, label_top, label_bot):
    """Transmission line, horizontal: open box between two wires."""
    ax.plot([x0, x0 + 0.25], [y, y], **K)
    ax.plot([x1 - 0.25, x1], [y, y], **K)
    ax.add_patch(plt.Rectangle((x0 + 0.25, y - 0.17), x1 - x0 - 0.5, 0.34, fill=False, **K))
    ax.text((x0 + x1) / 2, y + 0.3, label_top + ', ' + label_bot, ha='center', va='bottom',
            fontsize=FS)


def line_v(ax, x, y0, y1, label):
    ax.plot([x, x], [y0, y0 - 0.25], **K)
    ax.plot([x, x], [y1 + 0.25, y1], **K)
    ax.add_patch(plt.Rectangle((x - 0.17, y1 + 0.25), 0.34, y0 - y1 - 0.5, fill=False, **K))
    ax.text(x + 0.3, (y0 + y1) / 2, label, ha='left', va='center', fontsize=FS)


def port(ax, x, y, n, side='left'):
    ax.plot(x, y, 'o', mfc='white', mec='k', ms=6, mew=1.0, zorder=5)
    dx = -0.2 if side == 'left' else 0.2
    ax.text(x + dx, y, 'Port %d' % n, ha='right' if side == 'left' else 'left', va='center',
            fontsize=FS)


def resistor_to_ground(ax, x, y_top, label):
    """Vertical zig-zag load from y_top down, then ground."""
    ax.plot([x, x], [y_top, y_top - 0.3], **K)
    zz_y = np.linspace(y_top - 0.3, y_top - 1.3, 9)
    zz_x = x + np.array([0, -.12, .12, -.12, .12, -.12, .12, -.12, 0])
    ax.plot(zz_x, zz_y, **K)
    yb = y_top - 1.6
    ax.plot([x, x], [y_top - 1.3, yb], **K)
    for i, w in enumerate((0.3, 0.2, 0.1)):
        ax.plot([x - w, x + w], [yb - 0.09 * i, yb - 0.09 * i], **K)
    ax.text(x + 0.3, y_top - 0.8, label, ha='left', va='center', fontsize=FS)


def main():
    D = M.Data()
    lam = M.C0 / M.F0 * 1e3

    def sec(name):
        w, l, z = D.sec['TR.' + name]
        th = 360 * l * np.sqrt(M.msl_eps_eff(w, M.NOM['h'], M.NOM['eps_r'])) / lam
        return float(z), float(th)

    zact = json.load(open(os.path.join(REPO, 'results', 'antenna', 'feed', 'patch_ports',
                                       'summary.json')))['Zact_with_ring_f0']
    za = [zact[k] for k in sorted(zact)]

    fig, ax = plt.subplots(figsize=(13, 5.2))
    fig.patch.set_facecolor('white')
    ax.set_xlim(-0.8, 15.2)
    ax.set_ylim(-3.2, 4.0)
    ax.set_aspect('equal')
    ax.axis('off')
    yb = 3.0
    port(ax, 0, yb, 1)
    z, th = sec('input_50')
    line_h(ax, 0, 2.4, yb, '%.0f Ω' % z, '%.0f°' % th)
    z, th = sec('input_q')
    line_h(ax, 2.4, 4.6, yb, '%.0f Ω' % z, '90°')
    nodes = [4.6, 7.8, 11.0, 14.2]
    for k in range(4):
        x = nodes[k]
        ax.plot(x, yb, 'ko', ms=4)
        if k < 3:
            z, th = sec('ring%d' % (k + 1))
            line_h(ax, x, nodes[k + 1], yb, '%.1f Ω' % z, '90°')
        if k < 3:
            z1, _ = sec(TAPS[k] + '_tapq')
            z2, th2 = sec(TAPS[k] + '_50')
            line_v(ax, x, yb, 1.05, '%.1f Ω, 90°' % z1)
            line_v(ax, x, 1.05, -0.9, '%.0f Ω, %.0f°' % (z2, th2))
        else:
            z2, th2 = sec(TAPS[k] + '_50')
            line_v(ax, x, yb, -0.9, '%.0f Ω, %.0f°' % (z2, th2))
        port(ax, x, -0.9, k + 2)
        zr, zi = za[k]
        resistor_to_ground(ax, x, -0.9, '$Z_{act,%d}$' % (k + 2))
    fig.tight_layout()
    out = os.path.join(HERE, 'ring_feed_circuit.png')
    fig.savefig(out, dpi=170, facecolor='white')
    print(out)


if __name__ == '__main__':
    main()
