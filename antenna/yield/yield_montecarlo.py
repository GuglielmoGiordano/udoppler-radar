# -*- coding: utf-8 -*-
"""
Yield analysis, steps 3-4: feed circuit surrogate + Monte Carlo of the 4x4 CP array
====================================================================================

Surrogate of one manufactured board (broadside, 24.00-24.25 GHz):

* Feed: the two-level ring network (central ring -> 4 sub-array rings -> 16 patch
  transformers) as cascaded transmission lines. Every section keeps its drawn length;
  its width becomes w_drawn + dw_global + dw_local, and Z0 / eps_eff follow from the
  board's Dk and h through the Hammerstad-Jensen closed forms (patchsim.feed). The
  measured 9 deg/segment ring-junction excess is kept. Copper loss: R_s/(Z0 w)
  conductor attenuation on every line (35 um Cu, smooth).
* Elements: the 16 loads are the full-wave *active* impedances of the 2x2 patches
  (results/antenna/feed/patch_ports, L 3.108), de-embedded through the nominal
  94 ohm transformer to the patch edge, shifted in frequency by the fabrication
  sensitivity of the patch (step 2, patch_sensitivity.csv), then re-transformed by the
  board's actual transformer. Element broadside field per edge voltage: the
  simulated single edge-fed patch (yield_patch/nominal), shifted the same way.
* Array: sequential rotation of every element (2x2 and 4x4 level) in the CP basis.
* Calibration (delta method): the board's result is the full-wave 4x4 v2b result plus
  (surrogate(board) - surrogate(nominal)), for the reflection coefficient and the
  co/cross-pol fields, so the nominal board reproduces the full-wave exactly.

Monte Carlo: Dk, h and the etch bias are global per board, Gaussian with the
fabrication tolerance = 3 sigma (baseline) or 1 sigma (stress); plus local width
variation per line section and per patch (sigma 2 um, an assumption).
Pass, at every frequency of 24.00-24.25 GHz: S11 < -10 dB, AR < 3 dB,
realized co-pol gain >= 14 dBic.

    python antenna/yield/yield_montecarlo.py --prepare   # once: sim data -> mc_inputs.npz
    python antenna/yield/yield_montecarlo.py             # Monte Carlo (numpy only)

Outputs in results/antenna/yield/.
"""
import argparse
import csv
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'antenna', 'openems'))
from patchsim.feed import msl_z0, msl_eps_eff  # noqa: E402

OUT = os.path.join(REPO, 'results', 'antenna', 'yield')
NPZ = os.path.join(OUT, 'mc_inputs.npz')
SIMS = os.path.expanduser('~/openEMS_sims')
C0, MU0 = 299792458.0, 4e-7 * np.pi
F0 = 24.125e9
BAND = np.linspace(24.0e9, 24.25e9, 11)
NOM = dict(eps_r=3.66, h=0.168)
TOL = dict(dk=0.05, h=0.018, dw=0.020)          # Dk, h (mm), copper dimension (mm)
SIG_LOCAL = 0.002                                 # mm, local width variation (1 sigma)
CU_SIGMA = 5.8e7
RING_ORDER = ('BL', 'TL', 'TR', 'BR')
XFMR = dict(z=94.0, len=2.24)


# =============================================================================
# 1) data preparation (needs the openEMS sim folders, run once)
# =============================================================================
def prepare():
    import h5py
    import matplotlib
    matplotlib.use('Agg')
    from patchsim.ring_array4x4 import RingArray4x4
    from patchsim.sr_model import SRSubArrayModel
    import tempfile

    def ar_fields(path):
        with h5py.File(path, 'r') as h:
            f = np.array(h['nf2ff'].attrs['Frequency'], float)
            keys = ['f%d' % i for i in range(len(f))]
            et = np.array([h['nf2ff/E_theta/FD/' + k][()].ravel()[0] for k in keys])
            ep = np.array([h['nf2ff/E_phi/FD/' + k][()].ravel()[0] for k in keys])
        return f, et, ep

    tmp = tempfile.mkdtemp()
    # full-wave 4x4 v2b: broadside fields + reflection per unit incident voltage
    real = os.path.join(SIMS, 'array_4x4_ring_v2b')
    sr = RingArray4x4(d=7.5, L=3.108, sub_kw={}).build()
    m = SRSubArrayModel(sr, sim_path=tmp, min_cell=0.03).build()
    f4, et4, ep4 = ar_fields(os.path.join(real, 'nf2ff_ar_t0_p0.h5'))
    m.port.CalcPort(real, f4, ref_impedance=50.0, ref_plane_shift=m.y_ref - m.board[1])
    g4 = m.port.uf_ref / m.port.uf_inc
    pinc4 = np.real(m.port.P_inc)

    # single edge-fed patch (nominal yield run): field per voltage at the transformer input
    sys.path.insert(0, os.path.join(REPO, 'antenna', 'openems'))
    import yield_patch_sensitivity as yps
    yps.SIM_ROOT = tmp
    pm = yps.build_model('nominal')
    realp = os.path.join(SIMS, 'yield_patch', 'nominal')
    fp, etp, epp = ar_fields(os.path.join(realp, 'nf2ff_ar_t0_p0.h5'))
    pm.port.CalcPort(realp, fp, ref_impedance=50.0, ref_plane_shift=pm.x_port - pm.x_ref)
    vp = pm.port.uf_inc + pm.port.uf_ref                       # total V at transformer input
    gp = pm.port.uf_ref / pm.port.uf_inc

    za = np.loadtxt(os.path.join(REPO, 'results', 'antenna', 'feed', 'patch_ports', 'z_active.csv'),
                    delimiter=',')
    zact = za[:, 1::2] + 1j * za[:, 2::2]                      # BL, TL, TR, BR

    # section table of the 4x4 (drawn width, length, Z0)
    secs = [(s.name, float(s.width), float(s.length), float(s.z)) for s in sr.sections]
    np.savez(NPZ, f4=f4, et4=et4, ep4=ep4, g4=g4, pinc4=pinc4,
             fp=fp, etp=etp, epp=epp, vp=vp, gp=gp, fz=za[:, 0], zact=zact,
             sec_name=np.array([s[0] for s in secs]), sec_w=np.array([s[1] for s in secs]),
             sec_len=np.array([s[2] for s in secs]), sec_z=np.array([s[3] for s in secs]),
             elements=np.array([(n, r) for n, _, r, _ in sr.elements], dtype=object),
             ring_excess_deg=sr.sub.ring_excess_deg)
    print('wrote', NPZ)


# =============================================================================
# 2) surrogate
# =============================================================================
class Data:
    def __init__(self, path=NPZ):
        d = np.load(path, allow_pickle=True)
        for k in d.files:
            setattr(self, k, d[k])
        self.sec = {n: (w, l, z) for n, w, l, z in
                    zip(self.sec_name, self.sec_w, self.sec_len, self.sec_z)}
        self.elem = [(str(n), float(r)) for n, r in self.elements]
        self.ring_excess = float(self.ring_excess_deg)
        # patch sensitivities (step 2): shift of the CP resonance, GHz per unit
        rows = {r['run']: r for r in csv.DictReader(open(os.path.join(OUT, 'patch_sensitivity.csv')))}
        fa = {k: float(v['f_AR_min_GHz']) * 1e9 for k, v in rows.items()}
        self.sens = dict(dk=(fa['dk+'] - fa['dk-']) / (2 * TOL['dk']),
                         h=(fa['h+'] - fa['h-']) / (2 * TOL['h']),
                         dw=(fa['etch-'] - fa['etch+']) / (2 * TOL['dw']))
        self.cu_df = fa['cu35'] - fa['nominal']
        g = {k: float(v['gain_coPol_dBic']) for k, v in rows.items()}
        self.cu_dg = g['cu35'] - g['nominal']
        # the cu35 single-patch run also lost power in its own 94 ohm transformer and in the
        # 50 ohm line from the port measurement plane to it; those lines are counted again
        # in the array feed, so remove them from the patch-only copper loss
        nomw = dict(line=0.3682, xfmr=0.1070)            # drawn widths of the yield runs (mm)
        l_line = 14.0 / 2 - 0.75 - (3.108 / 2 + XFMR['len'])   # x_port - MeasPlaneShift - x_ref
        loss = 0.0
        for w, ln in ((nomw['xfmr'], XFMR['len']), (nomw['line'], l_line)):
            z = msl_z0(w, NOM['h'], NOM['eps_r'])
            rs = np.sqrt(np.pi * F0 * MU0 / CU_SIGMA)
            loss += 8.686 * rs / (z * w * 1e-3) * ln * 1e-3  # dB
        self.cu_feed_in_patch_run_dB = loss
        self.cu_dg_raw = self.cu_dg
        self.cu_dg = self.cu_dg + loss


def interp_c(x, xp, fp):
    return np.interp(x, xp, fp.real) + 1j * np.interp(x, xp, fp.imag)


def line_abcd(f, w, length, eps_r, h, copper, excess_deg=0.0):
    """ABCD (2x2xNf) of a microstrip of width w (mm), length (mm) on (eps_r, h)."""
    w = max(w, 0.02)
    z = msl_z0(w, h, eps_r)
    ee = msl_eps_eff(w, h, eps_r)
    beta = 2 * np.pi * f * np.sqrt(ee) / C0 * 1e-3                 # rad/mm
    th = beta * length + np.deg2rad(excess_deg) * f / F0
    alpha = 0.0
    if copper:
        rs = np.sqrt(np.pi * f * MU0 / CU_SIGMA)
        alpha = rs / (z * w * 1e-3) * 1e-3                         # Np/mm
    gl = alpha * length + 1j * th
    ch, sh = np.cosh(gl), np.sinh(gl)
    return np.array([[ch, z * sh], [sh / z, ch]]), z


def through(m, zl):
    """Input impedance and V_load/V_in of ABCD m loaded by zl."""
    zin = (m[0, 0] * zl + m[0, 1]) / (m[1, 0] * zl + m[1, 1])
    return zin, 1 / (m[0, 0] + m[0, 1] / zl)


def chain(mats):
    out = mats[0]
    for m in mats[1:]:
        out = np.einsum('ijf,jkf->ikf', out, m)
    return out


def ring(f, sec, zl, prefix, b):
    """Series ring as in RingSRSubArray.circuit: returns (Zin at the input_q start,
    voltage transfer from that point to each of the 4 tap loads)."""
    def m(name):
        w, l, _ = sec[prefix + name]
        exc = D.ring_excess if name.startswith('ring') else 0.0
        return line_abcd(f, w + b['dw'](prefix + name), l, b['eps_r'], b['h'], b['cu'], exc)[0]
    taps = []
    for k, n in enumerate(RING_ORDER):
        names = ([n + '_tapq'] if k < 3 else []) + [n + '_50']
        taps.append(through(chain([m(x) for x in names]), zl[k]))
    zn, tr = [None] * 4, [None] * 3
    zn[3] = taps[3][0]
    for k in (2, 1, 0):
        zd, tr[k] = through(m('ring%d' % (k + 1)), zn[k + 1])
        zn[k] = 1 / (1 / zd + 1 / taps[k][0])
    zi, tin = through(m('input_q'), zn[0])
    out, v = [], tin
    for k in range(4):
        out.append(v * taps[k][1])
        if k < 3:
            v = v * tr[k]
    return zi, out


def board_response(f, b):
    """Surrogate fields/reflection of one board, per unit incident voltage at the main
    input. b: eps_r, h, cu (bool), dw(section name) -> mm, df(element name) -> Hz."""
    # elements: active Z at the transformer end -> patch edge -> shift -> board transformer
    m_nom = line_abcd(f, D.sec['TR.BL_xfmr'][0], XFMR['len'], NOM['eps_r'], NOM['h'], False)[0]
    zl, ve, nm = {}, {}, {}
    for q in ('TR', 'BR', 'BL', 'TL'):
        for k, n in enumerate(RING_ORDER):
            name = q + '.' + n
            df = b['df'](name)
            za = interp_c(f - df, D.fz, D.zact[:, k])
            # de-embed the nominal transformer: Z_edge from Z_in = ABCD * Z_edge
            mi = np.array([[m_nom[1, 1], -m_nom[0, 1]], [-m_nom[1, 0], m_nom[0, 0]]])
            z_edge = (mi[0, 0] * za + mi[0, 1]) / (mi[1, 0] * za + mi[1, 1])
            wx = D.sec[q + '.' + n + '_xfmr'][0] + b['dw'](name + '_xfmr')
            mx = line_abcd(f, wx, XFMR['len'] - b['dw'](name + '_xfmr'), b['eps_r'], b['h'], b['cu'])[0]
            zl[name], ve[name] = through(mx, z_edge)         # Z at transformer end, V_edge/V
    # single patch: field per edge voltage
    m_p = line_abcd(D.fp, D.sec['TR.BL_xfmr'][0], XFMR['len'], NOM['eps_r'], NOM['h'], False)[0]
    zp = 50 * (1 + D.gp) / (1 - D.gp)
    mpi = np.array([[m_p[1, 1], -m_p[0, 1]], [-m_p[1, 0], m_p[0, 0]]])
    zpe = (mpi[0, 0] * zp + mpi[0, 1]) / (mpi[1, 0] * zp + mpi[1, 1])
    vedge_p = D.vp * through(m_p, zpe)[1]
    eL_p = (D.etp - 1j * D.epp) / np.sqrt(2) / vedge_p * D.k_elem
    eR_p = (D.etp + 1j * D.epp) / np.sqrt(2) / vedge_p * D.k_elem
    # sub-arrays
    zsub, tsub = {}, {}
    for q in ('TR', 'BR', 'BL', 'TL'):
        zq, tq = ring(f, D.sec, [zl[q + '.' + n] for n in RING_ORDER], q + '.', b)
        w, l, _ = D.sec[q + '.input_50']
        z_in50, t50 = through(line_abcd(f, w + b['dw'](q + '.input_50'), l, b['eps_r'], b['h'], b['cu'])[0], zq)
        zsub[q] = z_in50
        tsub[q] = [t50 * t for t in tq]
    # central ring: loads = sub-array inputs, order of QUADS[3] (TR, BR, BL, TL)
    order = ('TR', 'BR', 'BL', 'TL')
    sec_c = {('c.' + k[len('c.'):]) if k.startswith('c.') else k: v for k, v in D.sec.items()}
    # map the central ring names onto the generic ring() names
    cmap = {}
    for k, (n, gen) in enumerate(zip(order, RING_ORDER)):
        if ('c.%s_tapq' % n) in D.sec:
            cmap['c.' + gen + '_tapq'] = D.sec['c.%s_tapq' % n]
        cmap['c.' + gen + '_50'] = D.sec['c.%s_50' % n]
    for k in (1, 2, 3):
        cmap['c.ring%d' % k] = D.sec['c.ring%d' % k]
    cmap['c.input_q'] = D.sec['input_q']
    zc, tc = ring(f, cmap, [zsub[n] for n in order], 'c.', b)
    w, l, _ = D.sec['input_50']
    zi, tin = through(line_abcd(f, w + b['dw']('input_50'), l, b['eps_r'], b['h'], b['cu'])[0], zc)
    g = (zi - 50) / (zi + 50)
    v_main = tin * (1 + g)                        # incident voltage 1 at the main input
    EL = np.zeros_like(f, complex)
    ER = np.zeros_like(f, complex)
    for (name, rot) in D.elem:
        q, n = name.split('.')
        k = RING_ORDER.index(n)
        v_t = v_main * tc[order.index(q)] * tsub[q][k]          # V at the transformer end
        v_e = v_t * ve[name]
        df = b['df'](name)
        amp = 10 ** (b['dg'] / 20)
        ps = np.exp(1j * D.rot_sign * np.deg2rad(rot))
        EL += amp * v_e * interp_c(f - df, D.fp, eL_p) * ps
        ER += amp * v_e * interp_c(f - df, D.fp, eR_p) / ps
    return g, EL, ER


DESIGN_DF = 0.0          # what-if: every patch re-centred by this much (Hz)


def make_board(dk=0.0, dh=0.0, dw=0.0, cu=True, local=None, rng=None):
    """dk, dh (mm), dw (mm, + = wider copper) global; local: dict of per-name extra dw."""
    loc = local if local is not None else {}

    def dw_of(name):
        return dw + loc.get(name, 0.0)

    def df_of(name):                               # patch resonance shift (Hz)
        return (D.sens['dk'] * dk + D.sens['h'] * dh + D.sens['dw'] * dw_of(name + '.patch')
                + (D.cu_df if cu else 0.0) + DESIGN_DF)
    return dict(eps_r=NOM['eps_r'] + dk, h=NOM['h'] + dh, cu=cu, dw=dw_of, df=df_of,
                dg=(D.cu_dg if cu else 0.0))


class Calibrated:
    """Delta calibration of the surrogate on the full-wave v2b."""
    def __init__(self, f):
        self.f = f
        self.g0, self.L0, self.R0 = board_response(f, make_board(cu=False))
        self.gfw = interp_c(f, D.f4, D.g4)
        Lfw = interp_c(f, D.f4, (D.et4 - 1j * D.ep4) / np.sqrt(2))
        Rfw = interp_c(f, D.f4, (D.et4 + 1j * D.ep4) / np.sqrt(2))
        self.k = Lfw / self.L0
        self.Rres = Rfw - self.k * self.R0
        pinc = np.interp(f, D.f4, D.pinc4)
        self.gnorm = 4 * np.pi / (2 * 376.73 * pinc)

    def metrics(self, b):
        g, L, R = board_response(self.f, b)
        gam = self.gfw + (g - self.g0)
        Lc, Rc = self.k * L, self.k * R + self.Rres
        s11 = 20 * np.log10(np.abs(gam))
        a, c = np.abs(Lc), np.abs(Rc)
        ar = 20 * np.log10((a + c) / np.maximum(a - c, 1e-30))
        gain = 10 * np.log10(np.abs(Lc) ** 2 * self.gnorm)
        return s11, ar, gain


def summarize(s11, ar, gain):
    return dict(S11_max=float(s11.max()), AR_max=float(ar.max()), G_min=float(gain.min()),
                ok=bool(s11.max() < -10 and ar.max() < 3 and gain.min() >= 14))


# =============================================================================
# 3) Monte Carlo
# =============================================================================
def run_mc(n, k_sigma, seed, cal, local_names):
    rng = np.random.default_rng(seed)
    res = []
    for i in range(n):
        dk = rng.normal(0, TOL['dk'] / k_sigma)
        dh = rng.normal(0, TOL['h'] / k_sigma)
        dw = rng.normal(0, TOL['dw'] / k_sigma)
        local = dict(zip(local_names, rng.normal(0, SIG_LOCAL, len(local_names))))
        s = summarize(*cal.metrics(make_board(dk, dh, dw, True, local)))
        s.update(dk=dk, dh=dh, dw=dw)
        res.append(s)
    return res


def main():
    global D
    ap = argparse.ArgumentParser()
    ap.add_argument('--prepare', action='store_true')
    ap.add_argument('-n', type=int, default=10000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--element', choices=('embedded', 'isolated'), default='embedded',
                    help='embedded: the single-patch element is corrected by the full-wave '
                         '4x4 / surrogate ratio before being shifted (default); isolated: the '
                         'bare single patch (more frequency-selective, pessimistic bound)')
    ap.add_argument('--band', type=float, nargs=2, default=(24.0, 24.25), metavar=('FLO', 'FHI'),
                    help='pass band in GHz (default 24.00 24.25)')
    ap.add_argument('--design-df', type=float, default=0.0,
                    help='design re-centring of every patch, MHz (- = longer L)')
    ap.add_argument('--out-tag', default='', help='suffix of the output folder')
    a = ap.parse_args()
    global BAND, DESIGN_DF, BLAB
    BAND = np.linspace(a.band[0] * 1e9, a.band[1] * 1e9,
                       int(round((a.band[1] - a.band[0]) / 0.025)) + 1)
    BLAB = '%.2f-%.2f GHz' % tuple(a.band)
    DESIGN_DF = a.design_df * 1e6
    if a.prepare:
        prepare()
        return
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    D = Data()
    D.k_elem = np.ones_like(D.fp, dtype=complex)
    global OUTMC
    OUTMC = OUT if a.element == 'isolated' else os.path.join(OUT, 'mc_embedded')
    if a.out_tag:
        OUTMC = os.path.join(OUT, ('mc_embedded' if a.element == 'embedded' else 'mc_isolated')
                             + '_' + a.out_tag)
    os.makedirs(OUTMC, exist_ok=True)
    # CP rotation sign: the one that makes the nominal array co-polar (LHCP)
    best = None
    for sgn in (+1, -1):
        D.rot_sign = sgn
        _, L, R = board_response(np.array([F0]), make_board(cu=False))
        if best is None or abs(L[0]) > best[1]:
            best = (sgn, abs(L[0]), abs(R[0]))
    D.rot_sign = best[0]
    if a.element == 'embedded':
        # embedded element: give the element the frequency response that makes the nominal
        # surrogate equal to the full-wave 4x4 (array of embedded elements), then shift that
        _dd, DESIGN_DF = DESIGN_DF, 0.0                 # calibrate on the drawn (v2b) design
        _, L0, _ = board_response(D.fp, make_board(cu=False))
        DESIGN_DF = _dd
        D.k_elem = interp_c(D.fp, D.f4, (D.et4 - 1j * D.ep4) / np.sqrt(2)) / L0
        D.k_elem = D.k_elem / D.k_elem[int(np.argmin(abs(D.fp - F0)))]   # keep the f0 scale

    f_plot = np.linspace(23.6e9, 24.65e9, 43)
    _dd, DESIGN_DF = DESIGN_DF, 0.0         # calibration reference = the drawn v2b design
    cal = Calibrated(BAND)
    calp = Calibrated(f_plot)
    DESIGN_DF = _dd
    # sanity / calibration report
    g0, L0, R0 = board_response(np.array([F0]), make_board(cu=False))
    s_nom = cal.metrics(make_board(cu=False))
    s_cu = cal.metrics(make_board(cu=True))
    i0 = int(np.argmin(abs(BAND - F0)))
    calib = dict(
        rot_sign=D.rot_sign,
        sensitivities_MHz_per_unit={k: v / 1e6 for k, v in D.sens.items()},
        copper_patch_shift_MHz=D.cu_df / 1e6, copper_patch_gain_dB=D.cu_dg,
        copper_patch_gain_raw_dB=D.cu_dg_raw,
        copper_line_loss_removed_from_patch_run_dB=D.cu_feed_in_patch_run_dB,
        surrogate_raw_nominal_f0=dict(S11_dB=float(20 * np.log10(abs(g0[0]))),
                                      AR_dB=float(20 * np.log10((abs(L0[0]) + abs(R0[0])) /
                                                                (abs(L0[0]) - abs(R0[0]))))),
        fullwave_v2b_f0=dict(S11_dB=float(s_nom[0][i0]), AR_dB=float(s_nom[1][i0]),
                             gain_dBic=float(s_nom[2][i0])),
        calibration_k_dB_f0=float(20 * np.log10(abs(cal.k[i0]))),
        nominal_with_copper_band=summarize(*s_cu),
        nominal_pec_band=summarize(*s_nom))
    print(json.dumps(calib, indent=1))

    # local variation: every line section + every patch
    local_names = list(D.sec.keys()) + [n + '.patch' for n, _ in D.elem] + \
        [n + '_xfmr' for n, _ in D.elem]

    out = {}
    for label, ks in (('baseline_tol_3sigma', 3.0), ('stress_tol_1sigma', 1.0)):
        res = run_mc(a.n, ks, a.seed, cal, local_names)
        ok = np.array([r['ok'] for r in res])
        S = np.array([r['S11_max'] for r in res])
        A = np.array([r['AR_max'] for r in res])
        G = np.array([r['G_min'] for r in res])
        thr = {str(t_): float(100 * ((S < -10) & (A < 3) & (G >= t_)).mean())
               for t_ in (12.0, 13.0, 13.5, 14.0, 14.5)}
        out[label] = dict(n=a.n, yield_pct=100 * ok.mean(), yield_vs_gain_threshold_pct=thr,
                          pass_S11_pct=100 * (S < -10).mean(), pass_AR_pct=100 * (A < 3).mean(),
                          pass_gain_pct=100 * (G >= 14).mean(),
                          S11_max_p50_p99=[float(np.percentile(S, 50)), float(np.percentile(S, 99))],
                          AR_max_p50_p99=[float(np.percentile(A, 50)), float(np.percentile(A, 99))],
                          G_min_p1_p50=[float(np.percentile(G, 1)), float(np.percentile(G, 50))])
        print(label, json.dumps(out[label], indent=1))
        fig, ax = plt.subplots(1, 3, figsize=(14, 4))
        for axi, x, lim, lab, good in ((ax[0], S, -10, 'worst in-band S11 (dB)', 'lt'),
                                       (ax[1], A, 3, 'worst in-band AR (dB)', 'lt'),
                                       (ax[2], G, 14, 'min in-band realized co-pol gain (dBic)', 'ge')):
            axi.hist(x, bins=60, color='C0', alpha=.8)
            axi.axvline(lim, color='C3', ls='--', label='limit %g' % lim)
            axi.set_xlabel(lab)
            axi.grid(alpha=.3)
            axi.legend()
        ax[0].set_ylabel('boards')
        fig.suptitle('4x4 CP array, Monte Carlo %d boards (%s): yield %.1f %% over %s'
                     % (a.n, label.replace('_', ' '), out[label]['yield_pct'], BLAB))
        fig.tight_layout()
        fig.savefig(os.path.join(OUTMC, 'mc_histograms_%s.png' % label), dpi=150)
        if label.startswith('baseline'):
            thr_x = np.linspace(11, 15, 81)
            thr_y = [100 * ((S < -10) & (A < 3) & (G >= tx)).mean() for tx in thr_x]
            fig2, ax2 = plt.subplots(figsize=(6.5, 4.2))
            ax2.plot(thr_x, thr_y, 'k-', lw=2)
            for tx in (12, 13, 14):
                yv = np.interp(tx, thr_x, thr_y)
                ax2.plot(tx, yv, 'o', color='C0')
                ax2.annotate('%.0f %%' % yv, (tx, yv), xytext=(6, 4), textcoords='offset points')
            ax2.set_xlabel('min in-band realized co-pol gain spec (dBic)')
            ax2.set_ylabel('yield (%)')
            ax2.set_title('Yield vs gain spec (S11 < -10 dB, AR < 3 dB, %s)\n'
                          '%d boards, tolerances = 3 sigma, %s element, design shift %+.0f MHz'
                          % (BLAB, a.n, a.element, DESIGN_DF / 1e6), fontsize=9)
            ax2.grid(alpha=.3)
            fig2.tight_layout()
            fig2.savefig(os.path.join(OUTMC, 'mc_yield_vs_gain_spec.png'), dpi=150)
            with open(os.path.join(OUTMC, 'mc_boards_baseline.csv'), 'w', newline='') as fh:
                w = csv.DictWriter(fh, fieldnames=list(res[0]))
                w.writeheader()
                w.writerows(res)

    # what-if: patches re-centred lower (longer L), baseline tolerances
    _design = DESIGN_DF
    whatif = {}
    for dfd in (-50e6, -100e6, -150e6):
        DESIGN_DF = _design + dfd
        calw = Calibrated(BAND)
        calw.g0, calw.L0, calw.R0 = cal.g0, cal.L0, cal.R0        # keep the nominal reference
        calw.k, calw.Rres = cal.k, cal.Rres
        rr = run_mc(max(a.n // 5, 200), 3.0, a.seed + 7, calw, local_names)
        nomw = summarize(*cal.metrics(make_board(cu=True)))
        whatif['%+d MHz (dL %+.3f mm)' % (dfd / 1e6, dfd / D.sens['dw'])] = dict(
            nominal_cu=nomw, yield_pct=100 * np.mean([r['ok'] for r in rr]), n=len(rr))
    DESIGN_DF = _design
    print('what-if', json.dumps(whatif, indent=1))
    out['whatif_recentre_baseline'] = whatif

    # tornado: each global parameter at +/- tolerance, others nominal (copper on)
    torn = {}
    for p, lab in (('dk', 'Dk +/-0.05'), ('dh', 'h +/-18 um'), ('dw', 'etch +/-20 um')):
        torn[lab] = {}
        for sgn in (+1, -1):
            kw = {p: sgn * TOL[{'dk': 'dk', 'dh': 'h', 'dw': 'dw'}[p]]}
            torn[lab][sgn] = summarize(*cal.metrics(make_board(cu=True, **kw)))
    nomc = summarize(*s_cu)
    fig, ax = plt.subplots(1, 3, figsize=(15, 3.8))
    for axi, key, lab in ((ax[0], 'G_min', 'min in-band gain (dBic)'),
                          (ax[1], 'AR_max', 'worst in-band AR (dB)'),
                          (ax[2], 'S11_max', 'worst in-band S11 (dB)')):
        names = list(torn)
        for j, n in enumerate(names):
            lo, hi = torn[n][-1][key], torn[n][+1][key]
            axi.barh(j - 0.2, lo - nomc[key], left=nomc[key], height=0.38, color='C0', label='-tol' if j == 0 else None)
            axi.barh(j + 0.2, hi - nomc[key], left=nomc[key], height=0.38, color='C1', label='+tol' if j == 0 else None)
        axi.axvline(nomc[key], color='k', lw=1)
        axi.set_yticks(range(len(names)))
        axi.set_yticklabels(names)
        axi.set_xlabel(lab)
        axi.grid(alpha=.3)
    ax[0].legend(loc='lower right', fontsize=8)
    fig.suptitle('Tornado: one tolerance at a time (+/- full tolerance), 35 um copper on')
    fig.tight_layout()
    fig.savefig(os.path.join(OUTMC, 'mc_tornado.png'), dpi=150)

    # corners
    corners = []
    for sk in (-1, 1):
        for sh in (-1, 1):
            for sw in (-1, 1):
                b = make_board(sk * TOL['dk'], sh * TOL['h'], sw * TOL['dw'], True)
                s = summarize(*cal.metrics(b))
                s.update(dk=sk * TOL['dk'], dh_mm=sh * TOL['h'], dw_mm=sw * TOL['dw'])
                corners.append(s)
    corners.sort(key=lambda s: (s['ok'], s['G_min'] - 14 + 3 - s['AR_max']))
    with open(os.path.join(OUTMC, 'mc_corners.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(corners[0]))
        w.writeheader()
        w.writerows(corners)

    # nominal-with-copper and worst corner over frequency
    fig, ax = plt.subplots(1, 3, figsize=(15, 4))
    wc = corners[0]
    for lab, b, st in (('nominal, PEC (= full-wave v2b)', make_board(cu=False), 'k-'),
                       ('nominal, 35 um Cu', make_board(cu=True), 'C0-'),
                       ('worst corner (Dk %+.2f, h %+.3f, w %+.3f)' % (wc['dk'], wc['dh_mm'], wc['dw_mm']),
                        make_board(wc['dk'], wc['dh_mm'], wc['dw_mm'], True), 'C3--')):
        s, r, g = calp.metrics(b)
        for axi, y in zip(ax, (s, r, g)):
            axi.plot(f_plot / 1e9, y, st, label=lab)
    for axi, lim, lab in zip(ax, (-10, 3, 14), ('S11 (dB)', 'AR (dB)', 'realized co-pol gain (dBic)')):
        axi.axhline(lim, color='C3', lw=.8, ls=':')
        axi.axvspan(BAND[0] / 1e9, BAND[-1] / 1e9, color='C2', alpha=.15)
        axi.set_xlabel('Frequency (GHz)')
        axi.set_ylabel(lab)
        axi.grid(alpha=.3)
    ax[1].set_ylim(0, 6)
    ax[2].set_ylim(10, 17)
    ax[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTMC, 'mc_nominal_vs_worst.png'), dpi=150)

    with open(os.path.join(OUTMC, 'yield_summary.json'), 'w') as fh:
        json.dump(dict(calibration=calib, montecarlo=out,
                       tornado={k: {str(s): v for s, v in d.items()} for k, d in torn.items()},
                       worst_corners=corners[:3], tolerances=TOL, sigma_local_mm=SIG_LOCAL,
                       element_model=a.element,
                       criteria=BLAB + ': S11<-10 dB, AR<3 dB, realized co-pol gain>=14 dBic',
                       band_GHz=[BAND[0] / 1e9, BAND[-1] / 1e9], design_df_MHz=DESIGN_DF / 1e6,
                       design_dL_mm=DESIGN_DF / D.sens['dw']),
                  fh, indent=2, default=float)
    print('corners (worst first):')
    for c in corners:
        print(c)


if __name__ == '__main__':
    main()
