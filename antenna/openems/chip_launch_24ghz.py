# -*- coding: utf-8 -*-
"""
BGT24LTR11 RF launch on the 4L-H01 board (0.168 mm RO4350B) — openEMS
=====================================================================

Step 1, chip impedance: the Infineon matching structure (UG133248 Fig. 13, 0.254 mm)
matches the chip to 50 ohm, so Z_chip = conj(Z seen from the pin into that structure).
Step 2, our launch: pad -> taper -> two sections -> GCPW + via fence -> array MSL,
scored by the reflection the chip sees, Gamma = (Zin - conj(Zchip)) / (Zin + Zchip).
Model and assumptions: patchsim/chip_launch.py.

    python antenna/openems/chip_launch_24ghz.py --case all            # 5 runs, in order
    python antenna/openems/chip_launch_24ghz.py --case ug_tx          # one run
    python antenna/openems/chip_launch_24ghz.py --case board_tx --sections "0.25,0.22,0.18;0.22,0.22,1.6;0.46,0.46,1.86"
    python antenna/openems/chip_launch_24ghz.py --case all --preview  # geometry only (no openEMS)
    python antenna/openems/chip_launch_24ghz.py --case all --postproc # re-read finished runs
    python antenna/openems/chip_launch_24ghz.py --circuit             # transmission-line design
    python antenna/openems/chip_launch_24ghz.py --case all --threads 2  # beside another long run

Cases: ug_tx, ug_rx (Infineon, 0.254 mm), bare_tx (board today: plain 50 ohm GCPW),
board_tx, board_rx (new matching). Run the ug_* cases first: board_* read Z_chip from them.
Raw data in ~/openEMS_sims/chip_launch/<case>, results in results/hardware/chip_launch/<case>/.
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from patchsim import chip_launch as cl  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(REPO_ROOT, 'results', 'hardware', 'chip_launch')
F0 = 24.125e9
BAND = (24.0e9, 24.25e9)
ORDER = ['ug_tx', 'ug_rx', 'bare_tx', 'board_tx', 'board_rx']


# ---------------------------------------------------------------- transmission-line model
C0 = 299792458.0


def _msl_z0(w, h, er):
    from patchsim.feed import msl_z0
    return msl_z0(w, h, er)


def _eeff(w, h, er):
    return (er + 1) / 2 + (er - 1) / 2 * (1 + 12 * h / w) ** -0.5


def _line(zl, w, L, f, h, er):
    z0 = _msl_z0(w, h, er)
    t = np.tan(2 * np.pi * f * np.sqrt(_eeff(w, h, er)) / C0 * L * 1e-3)
    return z0 * (zl + 1j * z0 * t) / (z0 + 1j * zl * t)


def circuit_zin(sections, f, h, er=3.66, zl=50.0, n=30):
    """Z seen from the pad looking into ``sections`` (pad side first) ended in zl."""
    z = zl
    for w0, w1, L in reversed(sections):
        for i in reversed(range(n)):
            w = w0 + (w1 - w0) * (i + 0.5) / n
            z = _line(z, w, L / n, f, h, er)
    return z


def circuit_zchip(port):
    return np.conj(circuit_zin(cl.ug133248(port).sections, F0, 0.254))


def circuit_design(port, w_min=0.15, dw=0.02, d_er=0.05):
    """Taper + two sections on 0.168 mm, worst case over etch and Dk (Nelder-Mead)."""
    from scipy.optimize import minimize
    zc = circuit_zchip(port)
    fs = np.linspace(*BAND, 6)

    def secs(p, d=0.0):
        w1, L1, w2, L2, Lt = p
        return [(0.25 + d, w1 + d, Lt), (w1 + d, w1 + d, L1), (w2 + d, w2 + d, L2)]

    def cost(p):
        w1, L1, w2, L2, Lt = p
        if min(w1, w2) < w_min or max(w1, w2) > 1.0 or min(L1, L2, Lt) < 0.1:
            return 1.0 + 10 * (max(0, w_min - min(w1, w2)) + max(0, 0.1 - min(L1, L2, Lt)))
        return max(abs(cl.gamma_chip(circuit_zin(secs(p, d), f, 0.168, er), zc))
                   for f in fs for d in (-dw, 0, dw) for er in (3.66 - d_er, 3.66 + d_er))
    best = None
    for w1 in (0.15, 0.2, 0.3):
        for w2 in (0.2, 0.4, 0.6):
            for L in (0.5, 1.0, 1.5):
                r = minimize(cost, [w1, L, w2, L, 0.3], method='Nelder-Mead',
                             options=dict(maxiter=4000, xatol=1e-4, fatol=1e-6))
                if best is None or r.fun < best.fun:
                    best = r
    return secs(best.x), 20 * np.log10(best.fun), zc


# ---------------------------------------------------------------- openEMS cases
def make(case, sections=None):
    kind, port = case.split('_')
    port = port.upper()
    if kind == 'ug':
        return cl.ug133248(port)
    if kind == 'bare':
        return cl.board_bare(port)
    return cl.board(port, sections)


def zchip_for(port):
    """Z_chip from the finished Infineon run, else the circuit estimate."""
    p = os.path.join(OUT, 'ug_%s' % port.lower(), 'summary.json')
    if os.path.exists(p):
        with open(p) as fh:
            z = json.load(fh)['Zs_f0_ohm']
        return np.conj(complex(*z)), 'openEMS ug_%s' % port.lower()
    return circuit_zchip(port), 'circuit model (ug run missing)'


def postproc(case, model, launch):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    out = os.path.join(OUT, case)
    os.makedirs(out, exist_ok=True)
    f, z = model.zin()
    port = case.split('_')[1].upper()
    i0 = np.argmin(abs(f - F0))
    band = (f >= BAND[0]) & (f <= BAND[1])
    s = {'case': case, 'h_mm': launch.h, 'sections_mm': launch.sections,
         'gcpw_len_mm': launch.gcpw_len,
         'Zs_f0_ohm': [float(z[i0].real), float(z[i0].imag)]}
    s11 = (z - 50) / (z + 50)
    s['S11_50ohm_f0_dB'] = float(20 * np.log10(abs(s11[i0])))
    if case.startswith('ug'):
        zc = np.conj(z[i0])
        s['Zchip_f0_ohm'] = [float(zc.real), float(zc.imag)]
        s['Zs_circuit_ohm'] = [float(np.conj(circuit_zchip(port)).real),
                               float(np.conj(circuit_zchip(port)).imag)]
        src = 'this run'
    else:
        zc, src = zchip_for(port)
    g = cl.gamma_chip(z, zc)
    gdb = 20 * np.log10(abs(g))
    s['Zchip_used_ohm'] = [float(zc.real), float(zc.imag)]
    s['Zchip_source'] = src
    s['Gamma_chip_f0_dB'] = float(gdb[i0])
    s['Gamma_chip_band_max_dB'] = float(gdb[band].max())
    s['mismatch_loss_band_max_dB'] = float(-10 * np.log10(1 - abs(g[band]).max() ** 2))
    with open(os.path.join(out, 'summary.json'), 'w') as fh:
        json.dump(s, fh, indent=2)
    np.savetxt(os.path.join(out, 'zin.csv'), np.c_[f / 1e9, z.real, z.imag, gdb],
               delimiter=',', header='f_GHz,Re_Zin,Im_Zin,Gamma_chip_dB', fmt='%.5f')

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4), num=case, clear=True)
    a1.plot(f / 1e9, z.real, label='Re Z (from pin)')
    a1.plot(f / 1e9, z.imag, label='Im Z')
    a1.axhline(zc.real, color='C0', ls=':', lw=1, label='conj(Z_chip)')
    a1.axhline(-zc.imag, color='C1', ls=':', lw=1)
    a1.set_ylabel('ohm')
    a2.plot(f / 1e9, gdb, label='|Γ| seen by the chip')
    a2.plot(f / 1e9, 20 * np.log10(abs(s11)), '--', label='|S11| re 50 Ω')
    a2.set_ylabel('dB')
    for a in (a1, a2):
        a.axvspan(BAND[0] / 1e9, BAND[1] / 1e9, color='0.9', zorder=0)
        a.set_xlabel('f (GHz)')
        a.grid(alpha=0.3)
        a.legend(fontsize=8)
    fig.suptitle('%s: Z_chip %.1f%+.1fj Ω (%s), max |Γ| in band %.1f dB'
                 % (case, zc.real, zc.imag, src, s['Gamma_chip_band_max_dB']), fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'zin_gamma.png'), dpi=150)
    print(json.dumps(s, indent=2))
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', default='all', help='%s or all' % ', '.join(ORDER))
    ap.add_argument('--sections', help='board_* only: "w0,w1,L;w0,w1,L;..." (mm, pad side first)')
    ap.add_argument('--preview', action='store_true', help='geometry plot only')
    ap.add_argument('--postproc', action='store_true', help='re-read a finished run')
    ap.add_argument('--circuit', action='store_true', help='transmission-line design only')
    ap.add_argument('--threads', type=int, default=0,
                    help='openEMS threads (0 = all); e.g. 2 beside another long run')
    a = ap.parse_args()

    if a.circuit:
        for port in ('TX', 'RX'):
            zc = circuit_zchip(port)
            bare = cl.gamma_chip(circuit_zin([(0.25, 0.25, 0.45), (0.315, 0.315, 4.45)],
                                             F0, 0.168), zc)
            secs, worst, _ = circuit_design(port)
            print('%s: Z_chip %.1f%+.1fj ohm; bare 50 ohm line |G| %.1f dB; design %s, '
                  'worst |G| %.1f dB' % (port, zc.real, zc.imag, 20 * np.log10(abs(bare)),
                                         [tuple(round(float(v), 3) for v in sec) for sec in secs], worst))
        return

    sections = None
    if a.sections:
        sections = [tuple(float(v) for v in sec.split(',')) for sec in a.sections.split(';')]
    cases = ORDER if a.case == 'all' else [a.case]
    for case in cases:
        launch = make(case, sections if case.startswith('board') else None)
        out = os.path.join(OUT, case)
        os.makedirs(out, exist_ok=True)
        cl.plot_geometry(launch, os.path.join(out, 'geometry.png'))
        if a.preview:
            print(case, 'geometry ->', out)
            continue
        m = cl.ChipLaunchModel(launch).build()
        if not a.postproc:
            m.run(**({'numThreads': a.threads} if a.threads else {}))
        postproc(case, m, launch)


if __name__ == '__main__':
    main()
