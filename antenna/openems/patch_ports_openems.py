# -*- coding: utf-8 -*-
"""
Patches alone, 4-port openEMS run: impedances seen by the ring (about 30 min)
=============================================================================

The four patches with their 94 Ω transformers, ring feed removed, one 50 Ω MSL
port at each transformer end (ports 2..5 = BL, TL, TR, BR, port 1 being the
sub-array input of the full layout). Only port 2 is excited: the layout is
invariant under a 90° rotation (BL → TL → TR → BR), so S is circulant and the
column S_k2 = s_m (m = k − 2) gives the whole 4x4 matrix.

From it:
    Z_kk    = 50 (1 + s_0)/(1 − s_0)            port alone, others matched
    Γact,k  = Σ_j S_kj a_j / a_k                 all four driven by the ring
            = s_0 + j s_1 − s_2 − j s_3          (ideal SR: a_j ∝ e^{−j(j−2)90°})
    Zact,k  = 50 (1 + Γact,k)/(1 − Γact,k)
then the ring circuit model is solved with the 4x4 patch matrix as load (exact
coupled solution, real a_j instead of the ideal ones), giving the real split
and tap phases and the Zact the ring actually sees.

    python antenna/openems/patch_ports_openems.py --L 3.108 --preview
    python antenna/openems/patch_ports_openems.py --L 3.108
    python antenna/openems/patch_ports_openems.py --L 3.108 --postproc

Outputs: results/antenna/feed/patch_ports[_tag]/ (geometry_mesh.png,
impedances.png, split.png, summary.json, s_column.csv, z_active.csv)
"""
import argparse
import json
import os
import sys

import numpy as np
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patchsim.ring_subarray import RingSRSubArray, RING_ORDER  # noqa: E402
from patchsim.feed_ports_model import PatchPortsModel  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
BAND = (24.0e9, 24.25e9)
Z0 = 50.0


def circulant(col):
    """4x4 S from the column of the excited port (index 0): S_kj = s_(k−j) mod 4."""
    return np.array([[col[(k - j) % 4] for j in range(4)] for k in range(4)])


def z_of(g):
    return Z0 * (1 + g) / (1 - g)


def ring_with_patches(sr, f, S):
    """Ring circuit loaded by the coupled patches (4x4 S at the transformer ends).
    Fixed-point iteration: loads = active impedances of the current excitation.
    Returns S11 at the input, a (incident waves into the patch ports), Zact."""
    zl = np.full(4, Z0, complex)
    a = None
    for _ in range(60):
        g, V = sr.circuit(f, zl)
        I = V / zl
        a_new = (V + Z0 * I) / (2 * np.sqrt(Z0))
        gact = (S @ a_new) / a_new
        zl_new = z_of(gact)
        if a is not None and np.max(np.abs(zl_new - zl)) < 1e-6:
            zl, a = zl_new, a_new
            break
        zl, a = 0.5 * zl + 0.5 * zl_new, a_new        # damped
    g, V = sr.circuit(f, zl)
    a = (V + Z0 * V / zl) / (2 * np.sqrt(Z0))
    return g, a, zl


def main(mode='full', L=None, z_in=None, ring_r=None, tag='', show=True):
    kw = {k: v for k, v in dict(L=L, z_in=z_in, ring_r=ring_r).items() if v is not None}
    sr = RingSRSubArray(**kw).build(verbose=True)
    sub = '_' + tag if tag else ''
    out = os.path.join(REPO_ROOT, 'results', 'antenna', 'feed', 'patch_ports' + sub)
    sim = os.path.join(os.path.expanduser('~'), 'openEMS_sims', 'patch_ports' + sub)
    os.makedirs(out, exist_ok=True)
    m = PatchPortsModel(sr, excite=RING_ORDER[0], sim_path=sim).build()
    m.plot_geometry(os.path.join(out, 'geometry_mesh.png'))
    if mode == 'preview':
        if show:
            plt.show()
        return None
    if mode == 'full':
        m.run()

    r = m.s_column()
    f = r['f']
    col = np.array([r[n] for n in RING_ORDER])                   # s_0..s_3, 4 x nf
    nf = len(f)
    ideal = np.exp(-1j * np.pi / 2 * np.arange(4))                # a_j, ring order
    z_self = z_of(col[0])
    g_ideal = np.array([(circulant(col[:, i]) @ ideal) / ideal for i in range(nf)]).T
    z_ideal = z_of(g_ideal)                                       # 4 x nf, equal by symmetry

    s11, aa, za = np.zeros(nf, complex), np.zeros((4, nf), complex), np.zeros((4, nf), complex)
    s11_unc, a_unc = np.zeros(nf, complex), np.zeros((4, nf), complex)
    for i, fi in enumerate(f):
        s11[i], aa[:, i], za[:, i] = ring_with_patches(sr, fi, circulant(col[:, i]))
        g0, V0 = sr.circuit(fi)                                   # matched 50 Ω loads
        s11_unc[i], a_unc[:, i] = g0, V0 / np.sqrt(Z0)
    gam_act = (za - Z0) / (za + Z0)
    p_in = np.abs(aa) ** 2 * (1 - np.abs(gam_act) ** 2)           # power accepted by each patch
    share = 10 * np.log10(p_in / p_in.sum(0))
    ph = np.unwrap(np.angle(aa), axis=1)
    err = (np.rad2deg(ph - ph[0]) + 90 * np.arange(4)[:, None] + 180) % 360 - 180
    p_unc = np.abs(a_unc) ** 2
    share_unc = 10 * np.log10(p_unc / p_unc.sum(0))
    fg = f / 1e9

    fig, ax = plt.subplots(2, 2, figsize=(11, 7.5), num='Patch impedances', clear=True)
    ax = ax.ravel()
    for k, lab in enumerate(['|s0| = |S22| (self)', '|s1| = |S32|', '|s2| = |S42|',
                             '|s3| = |S52|']):
        ax[0].plot(fg, 20 * np.log10(np.abs(col[k])), 'C%d' % k, label=lab)
    ax[0].set_ylabel('dB')
    ax[0].set_title('Patch ports alone (port 2 = BL excited)', fontsize=9)
    ax[1].plot(fg, z_self.real, 'k', label='Re Z22 (self)')
    ax[1].plot(fg, z_self.imag, 'k--', label='Im Z22')
    ax[1].plot(fg, z_ideal[0].real, 'C3', label='Re Zact (ideal SR)')
    ax[1].plot(fg, z_ideal[0].imag, 'C3--', label='Im Zact (ideal SR)')
    ax[1].set_ylabel('Ω')
    ax[1].set_title('Impedance at the transformer end', fontsize=9)
    for k, n in enumerate(RING_ORDER):
        ax[2].plot(fg, za[k].real, 'C%d' % k, label='Re Zact P%d %s' % (k + 2, n))
        ax[2].plot(fg, za[k].imag, 'C%d' % k, ls='--', lw=0.8)
    ax[2].set_ylabel('Ω')
    ax[2].set_title('Zact with the ring (circuit + coupled patches); dashed = Im', fontsize=9)
    ax[3].plot(fg, 20 * np.log10(np.abs(s11)), 'k', label='S11 ring + patches')
    ax[3].plot(fg, 20 * np.log10(np.abs(s11_unc)), 'k:', label='S11 ring, 50 Ω loads')
    ax[3].set_ylabel('dB')
    for a in ax:
        a.grid(alpha=0.3)
        a.axvspan(BAND[0] / 1e9, BAND[1] / 1e9, color='g', alpha=0.08)
        a.legend(fontsize=7)
        a.set_xlabel('f (GHz)')
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'impedances.png'), dpi=150)

    fig2, ax2 = plt.subplots(2, 1, figsize=(8, 7), sharex=True, num='Predicted split', clear=True)
    for k, n in enumerate(RING_ORDER):
        ax2[0].plot(fg, share[k], 'C%d' % k, label='P%d %s with patches' % (k + 2, n))
        ax2[0].plot(fg, share_unc[k], 'C%d' % k, ls='--', lw=0.8)
        ax2[1].plot(fg, err[k], 'C%d' % k, label='P%d %s' % (k + 2, n))
    ax2[0].axhline(-6.02, color='0.5', lw=0.8)
    ax2[0].set_ylabel('share of power into patches (dB)\n(dashed: 50 Ω loads)')
    ax2[1].set_ylabel('phase error of a_k vs 0/−90/−180/−270 (deg)')
    ax2[1].set_xlabel('f (GHz)')
    for a in ax2:
        a.grid(alpha=0.3)
        a.axvspan(BAND[0] / 1e9, BAND[1] / 1e9, color='g', alpha=0.08)
        a.legend(fontsize=7, ncol=2)
    ax2[0].set_title('Ring circuit loaded by the full-wave patch matrix', fontsize=10)
    fig2.tight_layout()
    fig2.savefig(os.path.join(out, 'split.png'), dpi=150)

    i0 = int(np.argmin(np.abs(f - sr.f0)))
    band = (f >= BAND[0]) & (f <= BAND[1])
    cz = lambda z: [float(z.real), float(z.imag)]  # noqa: E731
    summary = {
        'L_mm': sr.L, 'z_in_ohm': sr.z_in_t, 'ring_r_mm': float(sr.ring_r), 'f0_GHz': sr.f0 / 1e9,
        's_dB_f0': {'s%d' % k: float(20 * np.log10(abs(col[k, i0]))) for k in range(4)},
        's_deg_f0': {'s%d' % k: float(np.angle(col[k, i0], deg=True)) for k in range(4)},
        'Z_self_f0': cz(z_self[i0]),
        'Zact_ideal_SR_f0': cz(z_ideal[0, i0]),
        'Zact_with_ring_f0': {'P%d_%s' % (k + 2, n): cz(za[k, i0]) for k, n in enumerate(RING_ORDER)},
        'share_dB_f0': {'P%d_%s' % (k + 2, n): float(share[k, i0]) for k, n in enumerate(RING_ORDER)},
        'phase_error_deg_f0': {'P%d_%s' % (k + 2, n): float(err[k, i0])
                               for k, n in enumerate(RING_ORDER)},
        'S11_dB_f0': float(20 * np.log10(abs(s11[i0]))),
        'S11_dB_max_band': float(20 * np.log10(np.abs(s11[band])).max()),
        'Zin_f0': cz(z_of(s11[i0])),
    }
    with open(os.path.join(out, 'summary.json'), 'w') as fh:
        json.dump(summary, fh, indent=2)
    hdr = lambda names: 'f_Hz,' + ','.join('%s_re,%s_im' % (n, n) for n in names)  # noqa: E731
    np.savetxt(os.path.join(out, 's_column.csv'),
               np.column_stack([f] + [g(x) for x in col for g in (np.real, np.imag)]),
               delimiter=',', header=hdr(['S%d2' % (k + 2) for k in range(4)]))
    np.savetxt(os.path.join(out, 'z_active.csv'),
               np.column_stack([f] + [g(x) for x in za for g in (np.real, np.imag)]),
               delimiter=',', header=hdr(['Zact%d' % (k + 2) for k in range(4)]))
    print(json.dumps(summary, indent=2))
    print('Results in', out)
    if show:
        plt.show()
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Patches alone, 4-port openEMS run')
    ap.add_argument('--L', type=float, default=None, help='patch side, mm')
    ap.add_argument('--zin', type=float, default=None, help='input section impedance, ohm')
    ap.add_argument('--ring-r', type=float, default=None, help='ring centre-line radius, mm')
    ap.add_argument('--tag', default='')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--preview', action='store_true')
    g.add_argument('--postproc', action='store_true')
    a = ap.parse_args()
    main('preview' if a.preview else 'postproc' if a.postproc else 'full', a.L, a.zin, a.ring_r,
         a.tag)
