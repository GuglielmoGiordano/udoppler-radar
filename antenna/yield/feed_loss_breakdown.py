# -*- coding: utf-8 -*-
"""
Feed-network loss breakdown of the 4x4 ring array (v2b), section by section
==========================================================================

Uses the same circuit model as the yield Monte Carlo (yield_montecarlo.py): microstrip
ABCD sections (Hammerstad-Jensen Z0/eps_eff, 9 deg/segment ring-junction excess), loaded
by the active impedances of the 16 patches (openEMS port run) through their 94 ohm
quarter-wave transformers. To the conductor loss of that model it adds the dielectric
loss of the lines,

    alpha_d = k0 * eps_r (eps_eff - 1) tan_d / (2 sqrt(eps_eff) (eps_r - 1))   [Np/m]

and propagates the power through the tree (input line -> central ring -> 4 sub-array
input lines -> 4 rings -> taps -> transformers -> patch edges), so the dissipated power
of every section is P_in - P_out of that section.

Not in the circuit model (taken from the full-wave v2b instead, stated as such):
  * input mismatch       from the full-wave S11
  * patch losses         full-wave PEC radiation efficiency minus the line dielectric loss
                         of this model; copper of the patch from the single-patch Cu run
  * spurious radiation of the feed / pattern effects: they show up as the gap between
    the full-wave directivity and the aperture limit, not as a loss

    python antenna/yield/feed_loss_breakdown.py

Outputs: results/antenna/feed/loss_breakdown_v2b/{loss_breakdown.csv, loss_breakdown.json,
         loss_breakdown.png, gain_budget.png}
"""
import csv
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import yield_montecarlo as M  # noqa: E402

OUT = os.path.join(M.REPO, 'results', 'antenna', 'feed', 'loss_breakdown_v2b')
FREQS = np.array([24.05e9, 24.15e9, 24.25e9])
TAN_D = 0.0037                     # RO4350B (Rogers, 10 GHz value; same as the FDTD model)
LOSS = dict(cu=True, diel=True)    # which line losses are on


def line(f, w, length, excess_deg=0.0):
    """Lossy microstrip ABCD with conductor and/or dielectric loss (LOSS switches)."""
    eps_r, h = M.NOM['eps_r'], M.NOM['h']
    m, z = M.line_abcd(f, w, length, eps_r, h, LOSS['cu'], excess_deg)
    if LOSS['diel']:
        ee = M.msl_eps_eff(max(w, 0.02), h, eps_r)
        k0 = 2 * np.pi * f / M.C0
        ad = k0 * eps_r * (ee - 1) * TAN_D / (2 * np.sqrt(ee) * (eps_r - 1)) * 1e-3   # Np/mm
        # rebuild with the dielectric attenuation added to the propagation constant
        rs = np.sqrt(np.pi * f * M.MU0 / M.CU_SIGMA)
        alpha = (rs / (z * max(w, 0.02) * 1e-3) * 1e-3 if LOSS['cu'] else 0.0) + ad
        beta = 2 * np.pi * f * np.sqrt(ee) / M.C0 * 1e-3
        th = beta * length + np.deg2rad(excess_deg) * f / M.F0
        gl = alpha * length + 1j * th
        ch, sh = np.cosh(gl), np.sinh(gl)
        m = np.array([[ch, z * sh], [sh / z, ch]])
    return m


def pw(v, z):
    return 0.5 * np.abs(v) ** 2 * np.real(1 / z)


class Node:
    """zin and a power(V) that books the dissipated power of every section below."""
    def __init__(self, zin, fn):
        self.zin, self._fn = zin, fn

    def power(self, v, book):
        self._fn(v, book)


def l_node(f, name, w, length, load, group, excess=0.0):
    m = line(f, w, length, excess)
    zin, t = M.through(m, load.zin)

    def fn(v, book):
        vl = v * t
        book.setdefault((group, name), 0.0)
        book[(group, name)] = book[(group, name)] + pw(v, zin) - pw(vl, load.zin)
        load.power(vl, book)
    return Node(zin, fn)


def shunt(*nodes):
    zin = 1 / sum(1 / n.zin for n in nodes)

    def fn(v, book):
        for n in nodes:
            n.power(v, book)
    return Node(zin, fn)


def element(f, D, name, k):
    """Patch edge (de-embedded active Z) behind its 94 ohm transformer."""
    m_nom = M.line_abcd(f, D.sec['TR.BL_xfmr'][0], M.XFMR['len'], M.NOM['eps_r'], M.NOM['h'], False)[0]
    za = M.interp_c(f, D.fz, D.zact[:, k])
    mi = np.array([[m_nom[1, 1], -m_nom[0, 1]], [-m_nom[1, 0], m_nom[0, 0]]])
    z_edge = (mi[0, 0] * za + mi[0, 1]) / (mi[1, 0] * za + mi[1, 1])

    def patch(v, book):
        book.setdefault(('patches', 'delivered'), 0.0)
        book[('patches', 'delivered')] = book[('patches', 'delivered')] + pw(v, z_edge)
    edge = Node(z_edge, patch)
    return l_node(f, name + '_xfmr', D.sec[name + '_xfmr'][0], M.XFMR['len'], edge,
                  'transformers 94 ohm (x16)')


def ring_node(f, sec, loads, prefix, g_ring, g_tap, g_in):
    """Series ring (same topology as yield_montecarlo.ring)."""
    taps = []
    for k, n in enumerate(M.RING_ORDER):
        nd = loads[k]
        w, l, _ = sec[prefix + n + '_50']
        nd = l_node(f, prefix + n + '_50', w, l, nd, g_tap)
        if k < 3:
            w, l, _ = sec[prefix + n + '_tapq']
            nd = l_node(f, prefix + n + '_tapq', w, l, nd, g_tap)
        taps.append(nd)
    node = taps[3]
    for k in (2, 1, 0):
        w, l, _ = sec[prefix + 'ring%d' % (k + 1)]
        node = shunt(taps[k], l_node(f, prefix + 'ring%d' % (k + 1), w, l, node, g_ring,
                                     M.D.ring_excess))
    w, l, _ = sec[prefix + 'input_q']
    return l_node(f, prefix + 'input_q', w, l, node, g_in)


def network(f, D):
    sub = {}
    for q in ('TR', 'BR', 'BL', 'TL'):
        loads = [element(f, D, q + '.' + n, k) for k, n in enumerate(M.RING_ORDER)]
        r = ring_node(f, D.sec, loads, q + '.', '2x2 rings (x4)', '2x2 ring taps + 50 ohm stubs (x4)',
                      '2x2 ring input quarter-wave (x4)')
        w, l, _ = D.sec[q + '.input_50']
        sub[q] = l_node(f, q + '.input_50', w, l, r, '2x2 input lines 50 ohm (x4)')
    order = ('TR', 'BR', 'BL', 'TL')
    cmap = {}
    for gen, n in zip(M.RING_ORDER, order):
        if ('c.%s_tapq' % n) in D.sec:
            cmap['c.' + gen + '_tapq'] = D.sec['c.%s_tapq' % n]
        cmap['c.' + gen + '_50'] = D.sec['c.%s_50' % n]
    for k in (1, 2, 3):
        cmap['c.ring%d' % k] = D.sec['c.ring%d' % k]
    cmap['c.input_q'] = D.sec['input_q']
    c = ring_node(f, cmap, [sub[n] for n in order], 'c.', 'central ring',
                  'central ring taps + 50 ohm lines', 'central ring input quarter-wave')
    w, l, _ = D.sec['input_50']
    return l_node(f, 'input_50', w, l, c, 'main input line 50 ohm (11.6 mm)')


def breakdown(f, D):
    """Per-group dissipated power as a fraction of the accepted power."""
    root = network(np.array([f]), D)
    book = {}
    root.power(np.array([1.0 + 0j]), book)
    p_acc = float(pw(np.array([1.0 + 0j]), root.zin)[0])
    groups = {}
    for (g, _), p in book.items():
        groups[g] = groups.get(g, 0.0) + float(np.asarray(p)[0]) / p_acc
    return groups, root.zin[0]


def main():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    M.D = D = M.Data()
    os.makedirs(OUT, exist_ok=True)
    res = {}
    for fz in FREQS:
        r = {}
        for key, cu, di in (('total', True, True), ('conductor', True, False), ('dielectric', False, True)):
            LOSS.update(cu=cu, diel=di)
            r[key], zin = breakdown(fz, D)
        LOSS.update(cu=True, diel=True)
        res[fz] = r
    groups = [g for g in res[FREQS[0]]['total'] if g != 'patches']
    groups.sort(key=lambda g: -res[FREQS[1]]['total'][g])

    # full-wave anchors (v2b, PEC, tan_d 0.0037 in the substrate) and single-patch Cu run
    fw = json.load(open(os.path.join(M.REPO, 'results', 'antenna', 'array_4x4_ring_v2b', 'summary.json')))
    eff_fw = fw['axial_ratio']['radiation_efficiency_at_F0']
    d_fw = fw['pattern']['directivity_dBi']
    g_fw = fw['pattern']['co_pol_gain_broadside_dBic']
    s11_fw = fw['S11']['S11_dB_at_24.125GHz']
    ys = json.load(open(os.path.join(M.OUT, 'mc_embedded', 'yield_summary.json')))
    cu_patch_db = -ys['calibration']['copper_patch_gain_dB']        # +0.30 dB
    lam = M.C0 / M.F0 * 1e3
    d_ap = 10 * np.log10(4 * np.pi * (4 * 7.5) ** 2 / lam ** 2)

    rows = []
    for g in groups:
        row = {'section group': g}
        for fz in FREQS:
            for key in ('total', 'conductor', 'dielectric'):
                row['%s_%%_%.2f' % (key, fz / 1e9)] = round(100 * res[fz][key][g], 3)
            row['dB_%.2f' % (fz / 1e9)] = round(-10 * np.log10(1 - res[fz]['total'][g]), 3)
        rows.append(row)
    tot = {}
    for fz in FREQS:
        lt = sum(res[fz]['total'][g] for g in groups)
        lc = sum(res[fz]['conductor'][g] for g in groups)
        ld = sum(res[fz]['dielectric'][g] for g in groups)
        tot['%.2f' % (fz / 1e9)] = dict(feed_loss_pct=100 * lt, feed_loss_dB=-10 * np.log10(1 - lt),
                                         conductor_dB=-10 * np.log10(1 - lc),
                                         dielectric_dB=-10 * np.log10(1 - ld))
    with open(os.path.join(OUT, 'loss_breakdown.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    # gain budget at f0 (full-wave anchored)
    feed_diel_f0 = -10 * np.log10(1 - sum(res[FREQS[1]]['dielectric'][g] for g in groups))
    feed_cu_f0 = -10 * np.log10(1 - sum(res[FREQS[1]]['conductor'][g] for g in groups))
    eff_db = -10 * np.log10(eff_fw)
    budget = [
        ('aperture limit 4piA/lambda^2', d_ap),
        ('directivity shortfall (coupling, finite ground,\nfeed radiation, taper)', -(d_ap - d_fw)),
        ('feed lines: dielectric', -feed_diel_f0),
        ('patches: dielectric (full-wave PEC eff\nminus feed dielectric)', -(eff_db - feed_diel_f0)),
        ('mismatch + cross-pol', -(d_fw - eff_db - g_fw)),
        ('feed lines: copper 35 um', -feed_cu_f0),
        ('patches: copper', -cu_patch_db),
    ]
    g_end = sum(v for _, v in budget)
    summary = dict(freqs_GHz=list(FREQS / 1e9), tan_d=TAN_D, per_group=rows, totals=tot,
                   gain_budget_f0={k.replace('\n', ' '): float(v) for k, v in budget},
                   realized_gain_with_copper_estimate_dBic=float(g_end),
                   anchors=dict(fullwave_PEC_eff=eff_fw, fullwave_D_dBi=d_fw, fullwave_G_dBic=g_fw,
                                fullwave_S11_dB=s11_fw, aperture_D_dBi=d_ap))
    with open(os.path.join(OUT, 'loss_breakdown.json'), 'w') as fh:
        json.dump(summary, fh, indent=2, default=float)

    # bar chart: per-group loss (dB), conductor vs dielectric, at the 3 frequencies
    fig, ax = plt.subplots(figsize=(10, 5))
    y = np.arange(len(groups))
    hgt = 0.26
    for i, fz in enumerate(FREQS):
        c = [-10 * np.log10(1 - res[fz]['conductor'][g]) for g in groups]
        d = [-10 * np.log10(1 - res[fz]['dielectric'][g]) for g in groups]
        yy = y + (i - 1) * hgt
        ax.barh(yy, c, hgt, color='C%d' % i, label='%.2f GHz conductor' % (fz / 1e9))
        ax.barh(yy, d, hgt, left=c, color='C%d' % i, alpha=.4, hatch='//',
                label='%.2f GHz dielectric' % (fz / 1e9))
        if i == 1:
            for yi, ci, di in zip(yy, c, d):
                ax.text(ci + di + 0.005, yi, '%.2f dB' % (ci + di), va='center', fontsize=8)
    ax.set_yticks(y)
    ax.set_yticklabels(groups, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel('dissipated power, dB of the accepted power')
    t = tot['%.2f' % (FREQS[1] / 1e9)]
    ax.set_title('4x4 ring v2b feed loss by section (Cu 35 um + tan d %.4f): total %.2f dB at 24.15 GHz\n'
                 '(conductor %.2f dB, dielectric %.2f dB; circuit model)'
                 % (TAN_D, t['feed_loss_dB'], t['conductor_dB'], t['dielectric_dB']), fontsize=10)
    ax.grid(axis='x', alpha=.3)
    ax.legend(fontsize=7, ncol=3, loc='lower right')
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, 'loss_breakdown.png'), dpi=150)

    # waterfall: aperture limit -> realized gain with copper
    fig, ax = plt.subplots(figsize=(10, 4.8))
    lvl = 0.0
    for i, (lab, v) in enumerate(budget):
        if i == 0:
            ax.bar(i, v, color='0.5')
            lvl = v
            ax.text(i, v + 0.1, '%.1f dBi' % v, ha='center', fontsize=9)
            continue
        ax.bar(i, v, bottom=lvl, color='C3' if v < 0 else 'C2')
        ax.text(i, lvl + 0.1, '%+.2f' % v, ha='center', fontsize=9)
        lvl += v
    ax.bar(len(budget), lvl, color='C0')
    ax.text(len(budget), lvl + 0.1, '%.1f dBic' % lvl, ha='center', fontsize=9)
    ax.set_xticks(range(len(budget) + 1))
    ax.set_xticklabels([b[0] for b in budget] + ['realized co-pol\nwith copper'], fontsize=7, rotation=20,
                       ha='right')
    ax.set_ylim(12, 19.5)
    ax.set_ylabel('dB')
    ax.set_title('4x4 ring v2b gain budget at 24.125 GHz (full-wave anchored, circuit-model feed split)',
                 fontsize=10)
    ax.grid(axis='y', alpha=.3)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, 'gain_budget.png'), dpi=150)
    print(json.dumps(summary, indent=1, default=float))


if __name__ == '__main__':
    main()
