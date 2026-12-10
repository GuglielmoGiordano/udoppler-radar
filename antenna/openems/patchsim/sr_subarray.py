# -*- coding: utf-8 -*-
"""2x2 sequentially rotated (SR) sub-array: layout generator, electrical-length
solver, design-rule check and plots. Pure Python + numpy (shapely optional, for DRC).

Topology (local coordinates, sub-array centre at the origin, input from -y):

      TL(270°)        TR(180°)          element k: rotated α_k = k·90° CCW,
         │  ┌──A──┐     │               fed on the edge facing the centre
         └──┘  │  └─────┘               (pinwheel), through its own transformer
               │ meander (west)
      input ───M  (T: outputs N/S, input from E)
               │
         ┌──┐  B  ┌─────┐
      BL(0°)  └──┘     BR(90°)

  * pair A joins BR and TR, pair B joins TL and BL; M joins A and B.
  * every T has its two outputs collinear and the input perpendicular (symmetric T).
  * A and B use 70.7 Ω λ/4 sections on both output arms; M uses the openEMS-tuned
    stem transformer on its input (33 Ω × 1.95 mm, see tjunction_24ghz.py). All other lines are 50 Ω.

Sequential-rotation phasing for an LHCP element: rotating an LHCP element by α
CCW multiplies its co-pol field by e^{-jα}, so its feed must *lead* by α, i.e.
its line must be shorter by α/360·λg. Relative feed delays (in quarter waves):
BL 3 (≡ -1), BR 2, TR 1, TL 0. ``check_sr_phasing`` verifies this numerically.
"""
from dataclasses import dataclass, field

import numpy as np
import matplotlib.pyplot as plt

from .feed import msl_width, msl_eps_eff

C0 = 299792458.0


def rot(t_deg):
    t = np.deg2rad(t_deg)
    return np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])


@dataclass
class Section:
    """A straight or bent run of one impedance: centreline polyline + width."""
    pts: np.ndarray
    z: float
    width: float
    name: str

    @property
    def length(self):
        return float(np.sum(np.linalg.norm(np.diff(self.pts, axis=0), axis=1)))


def split_polyline(pts, s):
    """Split a polyline at arc length s → (first, second)."""
    pts = np.asarray(pts, float)
    acc = 0.0
    for i in range(len(pts) - 1):
        seg = np.linalg.norm(pts[i + 1] - pts[i])
        if acc + seg >= s - 1e-12:
            p = pts[i] + (pts[i + 1] - pts[i]) * (s - acc) / seg
            return np.vstack([pts[:i + 1], p]), np.vstack([p, pts[i + 1:]])
        acc += seg
    raise ValueError('split beyond polyline length')


@dataclass
class SRSubArray:
    d: float = 7.5                 # element spacing, mm (0.60 λ0)
    L: float = 3.117               # patch side
    cut: float = 0.27
    lt: float = 2.24               # 94 Ω transformer length
    z_t: float = 94.0
    h: float = 0.168
    eps_r: float = 3.66
    f0: float = 24.125e9
    spacing: float = 0.95          # node pitch M-B (room for the 0.68 mm wide 33 Ω transformer)
    clear: float = 0.5             # min line edge to (foreign) patch edge
    hand: str = 'LHCP'
    z_m: float = 33.0              # input transformer of the T at M (openEMS-tuned T: 33 Ω)
    len_m: float = 1.95            # its length, mm (tuned; textbook λg/4 = 1.798 at 35.4 Ω)
    z_a: float = 70.71             # arm transformers of the Ts at A and B
    len_a: float = None            # their length (None → λg/4)
    in_offset: float = 0.87        # x distance BL jog → input line (0.5 mm gap between 50 Ω lines)
    sections: list = field(default_factory=list, repr=False)

    # ---------------------------------------------------------------------------
    def __post_init__(self):
        self.w50 = msl_width(50, self.h, self.eps_r)
        self.w70 = msl_width(self.z_a, self.h, self.eps_r)
        self.w35 = msl_width(self.z_m, self.h, self.eps_r)
        self.wt = msl_width(self.z_t, self.h, self.eps_r)

    def beta(self, w):                       # rad / mm
        lg = C0 / self.f0 / np.sqrt(msl_eps_eff(w, self.h, self.eps_r)) * 1e3
        return 2 * np.pi / lg

    def qlen(self, w):                        # λg/4 in mm
        return np.pi / 2 / self.beta(w)

    @property
    def elements(self):
        """name, centre, rotation (deg), relative delay in quarter waves."""
        s = 1 if self.hand == 'LHCP' else -1
        h = self.d / 2
        base = [('BL', (-h, -h), 0), ('BR', (h, -h), 90), ('TR', (h, h), 180), ('TL', (-h, h), 270)]
        return [(n, np.array(c), r, ((3 - r // 90) if s > 0 else r // 90) % 4) for n, c, r in base]

    def feed_points(self, name):
        n, c, r, _ = [e for e in self.elements if e[0] == name][0]
        a = self.L / 2
        return c + rot(r) @ [a, 0], c + rot(r) @ [a + self.lt, 0]

    # ---------------------------------------------------------------------------
    def build(self, x1=None, m=None, verbose=False):
        """Lay out all lines. x1 (BL/TR jog) and m (meander depth) are solved for
        the SR phasing when None."""
        if x1 is None or m is None:
            x1, m = self.solve()
        self._x1, self._m = x1, m
        sp, a, h = self.spacing, self.L / 2, self.d / 2
        inner = h - a                                   # patch inner edge |coord|
        yB = -(inner - self.clear - self.w50 / 2)       # B as low as the clearance allows
        yA = -yB
        yM = yB + sp
        _, eBL = self.feed_points('BL')
        _, eBR = self.feed_points('BR')
        _, eTR = self.feed_points('TR')
        _, eTL = self.feed_points('TL')
        B, A, M = np.array([0, yB]), np.array([0, yA]), np.array([0, yM])
        q70 = self.len_a or self.qlen(self.w70)
        q35 = self.len_m or self.qlen(self.w35)

        arms = {  # polylines from the node outward to the transformer end
            'TL': [B, (eTL[0], yB), eTL],
            'BL': [B, (x1, yB), (x1, eBL[1]), eBL],
            'TR': [A, (-x1, yA), (-x1, eTR[1]), eTR],
            'BR': [A, (eBR[0], yA), eBR],
        }
        y_b1 = max(yM + 0.3, yA - 2 * sp)              # bottom leg of the meander
        y_t = y_b1 + sp                                 # top leg
        stemA = [M, (0, y_b1), (-m, y_b1), (-m, y_t), (0, y_t), A] if m > 1e-3 else [M, A]
        stemB = [M, B]
        x_in = x1 + (self.in_offset or sp)
        y_in0 = -(h + a + 1.0)                           # input enters below the patches
        inp = [(x_in, y_in0), (x_in, yM), M]

        S = []
        for k, pl in arms.items():                       # 70.7 Ω λ/4 next to the node
            t, rest = split_polyline(pl, q70)
            S += [Section(t, self.z_a, self.w70, k + '_q70'), Section(rest, 50, self.w50, k + '_50')]
        S += [Section(np.array(stemA, float), 50, self.w50, 'stemA'),
              Section(np.array(stemB, float), 50, self.w50, 'stemB')]
        inp = np.array(inp, float)
        L_in = Section(inp, 0, 0, '').length
        rest, t = split_polyline(inp, L_in - q35)         # input transformer next to M
        S += [Section(rest, 50, self.w50, 'input_50'), Section(t, self.z_m, self.w35, 'input_q35')]
        for n in ('BL', 'BR', 'TR', 'TL'):
            fp, te = self.feed_points(n)
            S.append(Section(np.array([fp, te]), self.z_t, self.wt, n + '_xfmr'))
        self.sections = S
        self.nodes = {'A': A, 'B': B, 'M': M}
        self.input_point = inp[0]
        if verbose:
            print('x1 = %.3f mm, meander depth m = %.3f mm, yB = %.3f' % (x1, m, yB))
        return self

    # ---------------------------------------------------------------------------
    def phase_from_M(self):
        """Electrical length (deg) from M to each patch edge, at f0."""
        ph = {}
        byname = {s.name: s for s in self.sections}
        for n in ('BL', 'BR', 'TR', 'TL'):
            stem = byname['stemA'] if n in ('BR', 'TR') else byname['stemB']
            parts = [stem, byname[n + '_q70'], byname[n + '_50'], byname[n + '_xfmr']]
            ph[n] = np.rad2deg(sum(self.beta(p.width) * p.length for p in parts))
        return ph

    def phase_errors(self):
        ph = self.phase_from_M()
        tgt = {n: 90 * dly for n, _, _, dly in self.elements}
        ref = ph['TL'] - tgt['TL']
        return {n: (ph[n] - ref - tgt[n] + 180) % 360 - 180 for n in ph}

    def solve(self):
        """Find x1 and m so that the relative feed phases are 0/90/180/270."""
        x1, m = 1.0, 1.0
        for _ in range(60):
            self.build(x1, m)
            e = self.phase_errors()
            # BL-TL sets x1 (2 dx1 of 50 Ω per unit), TR-TL sets m (2 dm of 50 Ω)
            b50 = np.rad2deg(self.beta(self.w50))
            x1 -= e['BL'] / (2 * b50)
            m -= e['TR'] / (2 * b50)
            if max(abs(v) for v in e.values()) < 0.01:
                break
        return x1, m

    # ---------------------------------------------------------------------------
    def drc(self):
        """Spacing checks. Returns a list of (what, gap_mm) violations."""
        try:
            from shapely.geometry import LineString, Polygon
        except ImportError:
            print('shapely not installed: DRC skipped (pip install shapely)')
            return None
        polys = []
        for s in self.sections:
            polys.append((s.name, LineString(s.pts).buffer(s.width / 2, cap_style=2, join_style=2)))
        viol = []
        # line-to-line: only sections that do not touch (different branches)
        for i in range(len(polys)):
            for j in range(i + 1, len(polys)):
                (ni, pi), (nj, pj) = polys[i], polys[j]
                if pi.buffer(1e-3).intersects(pj):
                    continue
                gap = pi.distance(pj)
                if gap < self.clear - 1e-6:
                    viol.append(('%s ↔ %s' % (ni, nj), round(gap, 3)))
        # line-to-patch
        for n, c, r, _ in self.elements:
            px, py = self.patch_outline(c, r)
            pp = Polygon(np.c_[px, py])
            for ns, ps in polys:
                if ns.startswith(n + '_xfmr'):
                    continue
                gap = pp.distance(ps)
                if gap < self.clear - 1e-6 and not pp.buffer(1e-3).intersects(ps):
                    viol.append(('patch %s ↔ %s' % (n, ns), round(gap, 3)))
        return viol

    def patch_outline(self, c, r):
        a, k = self.L / 2, self.cut
        p = np.array([(-a + k, -a), (a, -a), (a, a - k), (a - k, a), (-a, a), (-a, -a + k)])
        p = p @ rot(r).T + c
        p = np.vstack([p, p[:1]])
        return p[:, 0], p[:, 1]

    # ---------------------------------------------------------------------------
    def plot(self, ax=None, out_path=None, annotate=True):
        if ax is None:
            _, ax = plt.subplots(figsize=(8, 8), num='SR sub-array', clear=True)
        colors = {50: '#7a5c12', self.z_a: '#1f6fb2', self.z_m: '#2e8b57', self.z_t: '#b03a2e'}
        for n, c, r, dly in self.elements:
            px, py = self.patch_outline(c, r)
            ax.fill(px, py, color='#c8a24a', ec='k', lw=0.6, zorder=2)
            if annotate:
                ax.text(*c, '%s\nrot %d°\ndelay %d·λg/4' % (n, r, dly), ha='center', va='center',
                        fontsize=7.5, zorder=5)
        for s in self.sections:
            for p0, p1 in zip(s.pts[:-1], s.pts[1:]):
                ax.plot(*zip(p0, p1), color=colors.get(s.z, 'k'), solid_capstyle='projecting',
                        lw=max(s.width * 13, 0.8), zorder=3)
        for k, p in self.nodes.items():
            ax.plot(*p, 'o', ms=4, color='k', zorder=6)
            if annotate:
                ax.annotate(k, p, (p[0] + 0.25, p[1] + 0.2), fontsize=9, zorder=6)
        for z, lab in [(50, '50 Ω'), (self.z_a, '%.1f Ω arm transformer' % self.z_a),
                       (self.z_m, '%.1f Ω × %.2f mm input transformer' % (self.z_m, self.len_m or 0)),
                       (self.z_t, '%g Ω patch transformer' % self.z_t)]:
            ax.plot([], [], color=colors[z], lw=3, label=lab)
        h = self.d
        ax.set_xlim(-h, h)
        ax.set_ylim(-h - 0.5, h)
        ax.set_aspect('equal')
        ax.grid(alpha=0.2)
        ax.legend(loc='upper left', fontsize=8, framealpha=0.95)
        ax.set_xlabel('x (mm)')
        ax.set_ylabel('y (mm)')
        ax.set_title('2×2 SR sub-array, d = %.2f mm (%.2f λ0), %s' %
                     (self.d, self.d / (C0 / self.f0 * 1e3), self.hand), fontsize=10)
        if out_path:
            ax.figure.savefig(out_path, dpi=160)
        return ax


def check_sr_phasing(sub, delays_deg=None, element_ar_db=0.0):
    """Broadside co/cross-pol sum of the four rotated elements, fed with the
    given delays (deg, default 90° x the ideal delay index).

    element_ar_db : axial ratio of each (identical) element. With 0 dB the
    elements are already pure CP and the cross-pol is zero by construction; set
    e.g. 3 dB to see how well the sequential rotation cancels element cross-pol.
    Returns (co, cross), normalized so that 4 ideal in-phase elements give co = 1.
    """
    r = 10 ** (element_ar_db / 20)
    k = (r - 1) / (r + 1)                              # minor/major axis of the element
    sgn = 1j if sub.hand == 'LHCP' else -1j
    co = cross = 0
    for n, c, rdeg, dly in sub.elements:
        dl = delays_deg[n] if delays_deg else 90 * dly
        e = rot(rdeg) @ np.array([1, sgn * (1 - k) / (1 + k) if k else sgn]) * np.exp(-1j * np.deg2rad(dl))
        el = (e[0] - 1j * e[1]) / np.sqrt(2)          # LHCP component (see results.py)
        er = (e[0] + 1j * e[1]) / np.sqrt(2)
        co, cross = (co + el, cross + er) if sub.hand == 'LHCP' else (co + er, cross + el)
    norm = 4 * abs(np.array([1, sgn]) @ np.array([1, -1j]) / np.sqrt(2)) if sub.hand == 'LHCP' else \
        4 * abs(np.array([1, sgn]) @ np.array([1, 1j]) / np.sqrt(2))
    return abs(co) / norm, abs(cross) / norm
