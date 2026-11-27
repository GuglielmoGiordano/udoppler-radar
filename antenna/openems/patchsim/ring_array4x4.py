# -*- coding: utf-8 -*-
"""4x4 CP array: four ring-fed 2x2 SR sub-arrays, themselves sequentially
rotated and fed by a central ring (two-level sequential rotation).

    natural frame (built here)                after ``frame_rot`` (default 180°)
                 main input ↑ (top)                  the main input enters from −y,
      TL sub (rot 90)  │  TR sub (rot 0)             so the openEMS model can reuse
          ───── N ─────┤                             the bottom-edge MSL port.
            W  (ring)  E──── to TR                   Rotating the WHOLE array does
          ───── S ─────                              not change the CP sense.
      BL sub (rot 180)    BR sub (rot 270)

* Sub-array k sits in quadrant k with rotation 0/90/180/270 such that its input
  (the 50 Ω line leaving each 2x2 between two patches) lands in one arm of the
  central cross: TR→E arm, BR→S arm, BL→W arm, TL→N arm.
* The central ring is the same equal-split series ring as inside each 2x2
  (same impedances), fed at its E node; clockwise E → S → W → N gives the
  sub-arrays 0/90/180/270° — the sequential-rotation rule for rotations
  0/270/180/90 (delay = −rotation), so the second level is a valid SR too.
* All four central-tap → sub-array paths are 90° rotated copies of each other,
  so they have equal length by construction.
* The main input runs up the free (right) half of the N arm to the array edge.
  With the chip on that side, that is the side facing the chip.
"""
from dataclasses import dataclass, field

import numpy as np
import matplotlib.pyplot as plt

from .feed import msl_width
from .ring_subarray import RingSRSubArray, ring_impedances
from .sr_subarray import Section, rot, split_polyline

QUADS = (  # name, centre sign, sub-array rotation, central-ring order
    ('TR', (+1, +1), 0, 0),
    ('BR', (+1, -1), 270, 1),
    ('BL', (-1, -1), 180, 2),
    ('TL', (-1, +1), 90, 3),
)


def _xf(pts, r_deg, c):
    return np.asarray(pts, float) @ rot(r_deg).T + np.asarray(c, float)


@dataclass
class RingArray4x4:
    d: float = 7.5
    L: float = 3.117
    cut: float = 0.27
    sub_kw: dict = field(default_factory=dict)   # extra RingSRSubArray args (z_in, len_in, …)
    z_seg: tuple = (40.0, 48.0, 62.0)             # central ring segments
    z_in: float = None                            # main input section (None → ring_impedances)
    len_in: float = None
    x_main: float = None                          # x of the main input line (None → ring R)
    frame_rot: float = 180.0                      # rotate everything at the end
    clear: float = 0.5
    hand: str = 'LHCP'
    f0: float = 24.125e9
    h: float = 0.168
    eps_r: float = 3.66
    sections: list = field(default_factory=list, repr=False)

    def __post_init__(self):
        self.sub = RingSRSubArray(d=self.d, L=self.L, cut=self.cut, f0=self.f0, h=self.h,
                                  eps_r=self.eps_r, hand=self.hand, **self.sub_kw).build()
        s = self.sub
        self.w50, self.z_t, self.lt = s.w50, s.z_t, s.lt
        self.z_in_t, self.z_taps = ring_impedances(self.z_seg)
        if self.z_in is not None:
            self.z_in_t = self.z_in
        self.w_seg = [msl_width(z, self.h, self.eps_r) for z in self.z_seg]
        self.w_taps = [msl_width(z, self.h, self.eps_r) for z in self.z_taps]
        self.w_in_t = msl_width(self.z_in_t, self.h, self.eps_r)
        self.ring_r = s.ring_r
        self.node_ext = {'input_q': self.w_seg[0] / 2}

    # same helpers as the 2x2 ------------------------------------------------------
    beta = RingSRSubArray.beta
    qlen = RingSRSubArray.qlen
    patch_outline = RingSRSubArray.patch_outline
    drc = RingSRSubArray.drc

    def _sub_input_point(self, q):
        """Global point where sub-array q's own 50 Ω input line starts."""
        _, sg, r, _ = q
        c = np.array(sg) * self.d
        return _xf([self.sub.input_point], r, c)[0]

    @property
    def elements(self):
        out = []
        for q in QUADS:
            qn, sg, r, _ = q
            c = np.array(sg) * self.d
            for n, ce, re, dly in self.sub.elements:
                out.append(('%s.%s' % (qn, n), _xf([ce], r, c)[0], (re + r) % 360, dly))
        F = self.frame_rot
        return [(n, _xf([c], F, (0, 0))[0], (r + F) % 360, dl) for n, c, r, dl in out]

    # ---------------------------------------------------------------------------
    def build(self, verbose=False):
        R = self.ring_r
        S = []
        # 1) the four sub-arrays (all their sections, renamed and moved)
        for q in QUADS:
            qn, sg, r, _ = q
            c = np.array(sg) * self.d
            for sec in self.sub.sections:
                S.append(Section(_xf(sec.pts, r, c), sec.z, sec.width, '%s.%s' % (qn, sec.name)))
        # 2) central ring E → S → W → N (clockwise), taps at the four axis points
        taps = {'TR': np.array([R, 0.0]), 'BR': np.array([0.0, -R]),
                'BL': np.array([-R, 0.0]), 'TL': np.array([0.0, R])}
        order = [q[0] for q in sorted(QUADS, key=lambda q: q[3])]
        ang = {n: np.arctan2(taps[n][1], taps[n][0]) for n in order}
        for k in range(3):
            a0, a1 = ang[order[k]], ang[order[k + 1]]
            while a1 >= a0:
                a1 -= 2 * np.pi
            t = np.linspace(a0, a1, 25)
            S.append(Section(np.c_[R * np.cos(t), R * np.sin(t)], self.z_seg[k], self.w_seg[k],
                             'c.ring%d' % (k + 1)))
        # 3) central taps → sub-array input points (rotated copies of the E path)
        for k, n in enumerate(order):
            q = [x for x in QUADS if x[0] == n][0]
            p_end = self._sub_input_point(q)
            p0 = taps[n]
            u = p0 / np.linalg.norm(p0)                   # outward along the arm
            corner = u * np.dot(p_end, u)                  # turn point on the arm axis
            path = np.array([p0, corner, p_end])
            if k < 3:
                tq, rest = split_polyline(path, self.qlen(self.w_taps[k]))
                S.append(Section(tq, self.z_taps[k], self.w_taps[k], 'c.%s_tapq' % n))
                S.append(Section(rest, 50.0, self.w50, 'c.%s_50' % n))
            else:
                S.append(Section(path, 50.0, self.w50, 'c.%s_50' % n))
        # 4) main input: straight down the right half of the N arm into the E node
        xm = self.x_main if self.x_main is not None else R
        top = self.d + self.d / 2 + self.L / 2 + 1.0
        inp = np.array([(xm, top), (xm, 0.0)]) if abs(xm - R) < 1e-9 else \
            np.array([(xm, top), (xm, R + 0.6), (R, R + 0.6), (R, 0.0)])
        Ltot = Section(inp, 0, 0, '').length
        rest, tq = split_polyline(inp, Ltot - (self.len_in or self.qlen(self.w_in_t)))
        S.append(Section(rest, 50.0, self.w50, 'input_50'))
        S.append(Section(tq, self.z_in_t, self.w_in_t, 'input_q'))
        # 5) global frame rotation
        F = self.frame_rot
        self.sections = [Section(_xf(s.pts, F, (0, 0)), s.z, s.width, s.name) for s in S]
        self.input_point = self.sections[-2].pts[0]
        self.node_ext = {'input_q': self.w_seg[0] / 2}
        for q in QUADS:   # inner node extensions of each sub-array
            for k, v in self.sub.node_ext.items():
                self.node_ext['%s.%s' % (q[0], k)] = v
        if verbose:
            print('4x4: central ring R %.3f mm, taps %s Ω, main input %.1f Ω; %d sections'
                  % (R, [round(z, 1) for z in self.z_taps], self.z_in_t, len(self.sections)))
        return self

    # ---------------------------------------------------------------------------
    def phases(self, f=None):
        """Electrical length (deg) from the main E node to each of the 16 patch edges."""
        f = f or self.f0
        sc = f / self.f0
        by = {s.name: s for s in self.sections}
        ph_c, acc = {}, 0.0
        order = [q[0] for q in sorted(QUADS, key=lambda q: q[3])]
        for k, n in enumerate(order):
            if k > 0:
                r = by['c.ring%d' % k]
                acc += self.beta(r.width) * r.length
            path = ([by['c.%s_tapq' % n]] if k < 3 else []) + [by['c.%s_50' % n]]
            path += [by['%s.input_50' % n], by['%s.input_q' % n]]
            ph_c[n] = acc + sum(self.beta(s.width) * s.length for s in path)
        sub_sc = RingSRSubArray(d=self.d, L=self.L, cut=self.cut, f0=f, **self.sub_kw)
        sub_sc.sections = self.sub.sections
        ph_s = sub_sc.phase_from_input()
        out = {}
        for q in QUADS:
            for n in ph_s:
                out['%s.%s' % (q[0], n)] = np.rad2deg(ph_c[q[0]] * sc) + ph_s[n]
        return out

    def array_ar(self, f=None, element_ar_db=3.0):
        """Broadside co/cross sum of 16 identical elliptical elements with the
        layout's own feed phases (ideal amplitudes)."""
        ph = self.phases(f)
        r = 10 ** (element_ar_db / 20)
        k = (r - 1) / (r + 1)
        sgn = 1j if self.hand == 'LHCP' else -1j
        co = cr = 0
        for n, c, rd, _ in self.elements:
            e = rot(rd) @ np.array([1, sgn * (1 - k) / (1 + k)]) * np.exp(-1j * np.deg2rad(ph[n]))
            el, er = (e[0] - 1j * e[1]), (e[0] + 1j * e[1])
            co, cr = (co + el, cr + er) if self.hand == 'LHCP' else (co + er, cr + el)
        co, cr = abs(co), abs(cr)
        return 20 * np.log10((co + cr) / (co - cr)), co / (16 * abs(1 + (1 - k) / (1 + k)))

    # ---------------------------------------------------------------------------
    def plot(self, ax=None, out_path=None, annotate=True):
        if ax is None:
            _, ax = plt.subplots(figsize=(9, 9.5), num='Ring 4x4', clear=True)
        zs = sorted({round(s.z, 1) for s in self.sections})
        cmap = plt.get_cmap('viridis', len(zs))
        col = {z: cmap(i) for i, z in enumerate(zs)}
        col[50.0] = '#7a5c12'
        col[round(self.z_t, 1)] = '#b03a2e'
        for n, c, r, _ in self.elements:
            px, py = self.patch_outline(c, r)
            ax.fill(px, py, color='#c8a24a', ec='k', lw=0.5, zorder=2)
            if annotate:
                ax.text(*c, '%s\n%d°' % (n, r), ha='center', va='center', fontsize=6, zorder=5)
        for s in self.sections:
            ax.plot(s.pts[:, 0], s.pts[:, 1], color=col[round(s.z, 1)],
                    lw=max(s.width * 9, 0.6), solid_capstyle='butt', zorder=3)
        for z in zs:
            ax.plot([], [], color=col[z], lw=3, label='%.1f Ω' % z)
        e = 2 * self.d + 1
        ax.set_xlim(-e, e)
        ax.set_ylim(-e - 1.5, e)
        ax.set_aspect('equal')
        ax.grid(alpha=0.2)
        ax.legend(loc='upper left', fontsize=7, framealpha=0.95, ncol=3)
        ax.set_xlabel('x (mm)')
        ax.set_ylabel('y (mm)')
        ax.set_title('4×4 CP array: ring-fed 2×2 SR sub-arrays + central ring (2-level SR), '
                     'd = %.2f mm' % self.d, fontsize=9.5)
        if out_path:
            ax.figure.savefig(out_path, dpi=170)
        return ax
