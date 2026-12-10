# -*- coding: utf-8 -*-
"""Equivalent transmission-line circuit of the BGT24LTR11 RF launch (TX and RX), drawn as a
classic black-on-white schematic. Section widths/lengths from the board_* summary.json;
Z0 and electrical length at 24.125 GHz from the quasi-static microstrip model used by
chip_launch_24ghz.py (h = 0.168 mm, Dk 3.66); Z_chip from the full-wave ug_* runs.

    python results/hardware/chip_launch/make_launch_circuit.py  ->  launch_circuit.png
"""
import json, os, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'antenna', 'openems'))
import chip_launch_24ghz as C  # noqa: E402

K = dict(color='k', lw=1.0)
FS = 10
plt.rcParams['font.family'] = 'serif'
plt.rcParams['mathtext.fontset'] = 'dejavuserif'
H, ER, F0 = 0.168, 3.66, 24.125e9


def zth(w, L):
    z = C._msl_z0(w, H, ER)
    th = 360 * L * 1e-3 * F0 * np.sqrt(C._eeff(w, H, ER)) / C.C0
    return z, th


def tline(ax, x0, x1, y, top, bot):
    ax.plot([x0, x0 + .25], [y, y], **K); ax.plot([x1 - .25, x1], [y, y], **K)
    ax.add_patch(plt.Rectangle((x0 + .25, y - .17), x1 - x0 - .5, .34, fill=False, **K))
    ax.text((x0 + x1) / 2, y + .3, top, ha='center', va='bottom', fontsize=FS)
    ax.text((x0 + x1) / 2, y - .3, bot, ha='center', va='top', fontsize=FS - 1.5, color='0.3')


def ground(ax, x, y):
    for i, w in enumerate((.3, .2, .1)):
        ax.plot([x - w, x + w], [y - .09 * i, y - .09 * i], **K)


def source(ax, x, y_top, label):
    """Chip: impedance box from the top wire down to ground."""
    ax.plot([x, x], [y_top, y_top - .4], **K)
    ax.add_patch(plt.Rectangle((x - .22, y_top - 1.3), .44, .9, fill=False, **K))
    ax.plot([x, x], [y_top - 1.3, y_top - 1.7], **K); ground(ax, x, y_top - 1.7)
    ax.text(x - .35, y_top - .85, label, ha='right', va='center', fontsize=FS)


def port(ax, x, y, label):
    ax.plot(x, y, 'o', mfc='white', mec='k', ms=6, mew=1, zorder=5)
    ax.text(x + .2, y, label, ha='left', va='center', fontsize=FS)


def row(ax, y, case, zchip, title):
    s = json.load(open(os.path.join(HERE, case, 'summary.json')))
    secs = s['sections_mm'] + [(0.315, 0.315, s['gcpw_len_mm'])]
    ax.text(-1.6, y + 1.2, title, fontsize=FS + 1, weight='bold', ha='left')
    source(ax, -.6, y, '$Z_{chip}$ = %.1f %+.1fj Ω' % (zchip[0], zchip[1]))
    ax.plot([-.6, 0], [y, y], **K)
    port(ax, 0, y, ''); ax.text(0, y + .35, 'pin', ha='center', fontsize=FS - 1)
    x, widths = 0, (2.3, 2.6, 2.6, 2.6)
    names = ('taper', 'section 1', 'section 2', '50 Ω GCPW')
    for (w0, w1, L), dx, nm in zip(secs, widths, names):
        z0, th = zth((w0 + w1) / 2, L)
        top = '%.0f Ω, %.0f°' % (z0, th) if nm != '50 Ω GCPW' else '50 Ω, %.0f°' % th
        bot = ('%s\n%.3f→%.3f × %.2f mm' % (nm, w0, w1, L) if w0 != w1
               else '%s\n%.3f × %.2f mm' % (nm, w0, L))
        tline(ax, x, x + dx, y, top, bot)
        x += dx
    port(ax, x, y, 'to array input\n(0.35 mm MSL)')
    ax.text(x + 2.3, y - .05, '|Γ| ≤ %.1f dB, mismatch ≤ %.2f dB\n(24.05–24.25 GHz, full wave)'
            % (s['Gamma_chip_band_max_dB'], s['mismatch_loss_band_max_dB']),
            fontsize=FS - 1, va='center', color='0.25')


def main():
    zt = json.load(open(os.path.join(HERE, 'ug_tx', 'summary.json')))['Zchip_f0_ohm']
    zr = json.load(open(os.path.join(HERE, 'ug_rx', 'summary.json')))['Zchip_f0_ohm']
    fig, ax = plt.subplots(figsize=(14, 6))
    ax.set_xlim(-4.3, 15.5); ax.set_ylim(-3.6, 4.4); ax.set_aspect('equal'); ax.axis('off')
    row(ax, 2.6, 'board_tx', zt, 'TX (pin 11) → Tx array')
    row(ax, -1.6, 'board_rx', zr, 'RX (pin 3) → Rx array')
    fig.text(0.5, 0.02, 'Z, θ at 24.125 GHz (quasi-static microstrip, h 0.168 mm RO4350B, Dk 3.66); '
             '$Z_{chip}$ = conj(Z into the UG133248 structure), openEMS', ha='center', fontsize=8.5,
             color='0.3')
    fig.tight_layout()
    out = os.path.join(HERE, 'launch_circuit.png')
    fig.savefig(out, dpi=170, facecolor='white'); print(out)


if __name__ == '__main__':
    main()
