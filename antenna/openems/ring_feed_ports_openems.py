# -*- coding: utf-8 -*-
"""
Ring 2x2 feed network alone, 5-port openEMS run (about 10-15 min)
================================================================

Patches and 94 Ω transformers removed; a matched 50 Ω port at each transformer
end. Gives the real power split and tap phases of the ring, which the full
sub-array run only shows indirectly (|J| on the patches), and compares them with
the ABCD circuit model of the same layout.

    python antenna/openems/ring_feed_ports_openems.py --L 3.098 --zin 50 --preview
    python antenna/openems/ring_feed_ports_openems.py --L 3.098 --zin 50
    python antenna/openems/ring_feed_ports_openems.py --L 3.098 --zin 50 --straight  # old layout
    python antenna/openems/ring_feed_ports_openems.py ... --postproc

Outputs: results/antenna/feed/ring_ports[_straight][_tag]/ (geometry_mesh.png,
split.png, summary.json, ring_feed.s5p-style CSV)
"""
import argparse
import json
import os
import sys

import numpy as np
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patchsim.ring_subarray import RingSRSubArray, RING_ORDER  # noqa: E402
from patchsim.feed_ports_model import FeedPortsModel  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
BAND = (24.0e9, 24.25e9)


def circuit_split(sr, f):
    """Circuit-model voltages at the transformer ends (50 Ω loads), per frequency."""
    rows = []
    for fi in f:
        g, v = sr.circuit(fi)
        rows.append(np.r_[g, v])
    return np.array(rows)


def main(mode='full', L=None, z_in=None, len_in=None, straight=False, tag='', show=True,
         ring_r=None):
    kw = {k: v for k, v in dict(L=L, z_in=z_in, len_in=len_in, ring_r=ring_r).items()
          if v is not None}
    sr = RingSRSubArray(arc_bends=not straight, **kw).build(verbose=True)
    sub = '_straight' if straight else ''
    sub += '_' + tag if tag else ''
    out = os.path.join(REPO_ROOT, 'results', 'antenna', 'feed', 'ring_ports' + sub)
    sim = os.path.join(os.path.expanduser('~'), 'openEMS_sims', 'ring_ports' + sub)
    os.makedirs(out, exist_ok=True)
    m = FeedPortsModel(sr, sim_path=sim).build()
    m.plot_geometry(os.path.join(out, 'geometry_mesh.png'))
    if mode == 'preview':
        if show:
            plt.show()
        return None
    if mode == 'full':
        m.run()

    r = m.split()
    f = r['f']
    S = np.array([r[n] for n in RING_ORDER])                      # 4 x nf
    p = np.abs(S) ** 2
    ph = np.unwrap(np.angle(S), axis=1)
    err = np.rad2deg(ph - ph[0]) + 90 * np.arange(4)[:, None]      # ideal: −90° per tap
    err = (err + 180) % 360 - 180
    cir = circuit_split(sr, f)
    pc = np.abs(cir[:, 1:].T) ** 2
    phc = np.unwrap(np.angle(cir[:, 1:].T), axis=1)
    errc = (np.rad2deg(phc - phc[0]) + 90 * np.arange(4)[:, None] + 180) % 360 - 180

    fig, ax = plt.subplots(3, 1, figsize=(8, 10), sharex=True, num='Ring split', clear=True)
    fg = f / 1e9
    ax[0].plot(fg, 20 * np.log10(np.abs(r['S11'])), 'k', label='S11 (full-wave)')
    ax[0].plot(fg, 20 * np.log10(np.abs(cir[:, 0])), 'k--', label='S11 (circuit)')
    for k, n in enumerate(RING_ORDER):
        col = 'C%d' % k
        ax[1].plot(fg, 10 * np.log10(p[k] / p.sum(0)), col, label='%s full-wave' % n)
        ax[1].plot(fg, 10 * np.log10(pc[k] / pc.sum(0)), col, ls='--', lw=0.8)
        ax[2].plot(fg, err[k], col, label=n)
        ax[2].plot(fg, errc[k], col, ls='--', lw=0.8)
    ax[1].axhline(-6.02, color='0.5', lw=0.8)
    ax[0].set_ylabel('|S11| (dB)')
    ax[1].set_ylabel('share of output power (dB)\n(−6.02 = equal)')
    ax[2].set_ylabel('phase error vs 0/−90/−180/−270 (deg)')
    ax[2].set_xlabel('f (GHz)')
    for a in ax:
        a.grid(alpha=0.3)
        a.axvspan(BAND[0] / 1e9, BAND[1] / 1e9, color='g', alpha=0.08)
        a.legend(fontsize=7, ncol=2)
    ax[0].set_title('Ring feed alone: full-wave (solid) vs circuit (dashed)%s'
                    % (' — straight layout' if straight else ' — curved layout'), fontsize=10)
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'split.png'), dpi=150)

    i0 = int(np.argmin(np.abs(f - sr.f0)))
    s11 = r['S11'][i0]
    zin = 50 * (1 + s11) / (1 - s11)
    band = (f >= BAND[0]) & (f <= BAND[1])
    summary = {
        'layout': 'straight' if straight else 'curved', 'L_mm': sr.L, 'z_in_ohm': sr.z_in_t,
        'ring_r_mm': float(sr.ring_r),
        'f0_GHz': sr.f0 / 1e9,
        'S11_dB_f0': float(20 * np.log10(abs(s11))), 'Zin_f0': [float(zin.real), float(zin.imag)],
        'S11_dB_max_band': float(20 * np.log10(np.abs(r['S11'][band])).max()),
        'output_power_dB_f0': {n: float(10 * np.log10(p[k, i0])) for k, n in enumerate(RING_ORDER)},
        'share_dB_f0': {n: float(10 * np.log10(p[k, i0] / p[:, i0].sum()))
                        for k, n in enumerate(RING_ORDER)},
        'total_out_dB_f0': float(10 * np.log10(p[:, i0].sum())),
        'phase_error_deg_f0': {n: float(err[k, i0]) for k, n in enumerate(RING_ORDER)},
        'phase_error_deg_band_max': {n: float(np.abs(err[k, band]).max())
                                     for k, n in enumerate(RING_ORDER)},
        'circuit_share_dB_f0': {n: float(10 * np.log10(pc[k, i0] / pc[:, i0].sum()))
                                for k, n in enumerate(RING_ORDER)},
        'circuit_phase_error_deg_f0': {n: float(errc[k, i0]) for k, n in enumerate(RING_ORDER)},
    }
    with open(os.path.join(out, 'summary.json'), 'w') as fh:
        json.dump(summary, fh, indent=2)
    np.savetxt(os.path.join(out, 'sparams.csv'),
               np.column_stack([f] + [g(x) for x in [r['S11']] + list(S) for g in (np.real, np.imag)]),
               delimiter=',', header='f_Hz,' + ','.join(
                   '%s_re,%s_im' % (n, n) for n in ['S11'] + ['S_%s' % q for q in RING_ORDER]))
    print(json.dumps(summary, indent=2))
    print('Results in', out)
    if show:
        plt.show()
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Ring 2x2 feed alone, 5-port openEMS run')
    ap.add_argument('--L', type=float, default=None, help='patch side, mm (sets the tap positions)')
    ap.add_argument('--zin', type=float, default=None, help='input section impedance, ohm')
    ap.add_argument('--lin', type=float, default=None, help='input section length, mm')
    ap.add_argument('--ring-r', type=float, default=None,
                    help='ring centre-line radius, mm (default: mean λg/4 arcs, 1.169)')
    ap.add_argument('--straight', action='store_true', help='old straight layout (arc_bends=False)')
    ap.add_argument('--tag', default='')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--preview', action='store_true')
    g.add_argument('--postproc', action='store_true')
    a = ap.parse_args()
    main('preview' if a.preview else 'postproc' if a.postproc else 'full', a.L, a.zin, a.lin,
         a.straight, a.tag, ring_r=a.ring_r)
