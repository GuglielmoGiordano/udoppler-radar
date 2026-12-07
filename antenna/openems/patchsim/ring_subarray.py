# -*- coding: utf-8 -*-
"""2x2 sequentially rotated sub-array fed by a series RING (alternative to the
corporate T feed of ``sr_subarray.py``). Same patches, same positions, same
pinwheel patch transformers; only the network between the input and the four
patch-transformer ends changes.

          TL(270°)              TR(180°)
             │   ┌──── N ────┐     │          ring: open circle of radius R
             └── W    seg2    ───┐ │          around the centre, fed at S,
                 │seg1   seg3    E ┘          clockwise S → W → N → E;
                 └──── S ┘                    λg/4 between taps → the four
          BL(0°) ┘     └─ input (from SE)     patches get 0/90/180/270°.

Order along the ring (delay index): BL 0, TL 1, TR 2, BR 3. With the LHCP
rule "delay = (270° − rotation)" this is the same sequence shifted by 90°, so
it is a valid sequential rotation.

Equal split in a series feed: each tap k sees a λ/4 tap transformer that turns
the matched patch line (50 Ω) into R_k; R_k and the ring-segment impedances are
chosen so that tap k takes 1/(5−k) of the power still on the ring and the input
is matched (``ring_impedances``). The last tap (BR) is the ring end itself.

The ring arcs all have the same geometric length (π/2 · R) although their
impedances differ, so the electrical lengths differ by ~±1°; ``phase_errors``
reports what is left. Everything is single-layer, 0.168 mm RO4350B.

Curved routing (``arc_bends=True``, default): no 90° corners in the feed.
  * Each tap leg is offset from its patch-transformer end by jog = r_bend + s_bend,
    so one 50 Ω arc (r_bend) turns it onto the transformer axis and the 50 → 94 Ω
    step sits on a straight run (s_bend). The legs meet the ring where they cross
    it (taps at −56/−146/124/34°): 90° rotated copies, so the arcs stay λg/4.
  * The ring end (BR) leaves tangent to the ring and turns with two arcs.
  * The input climbs from the board edge and enters node 1 tangent to the ring.
``arc_bends=False`` gives the earlier straight layout (taps on the axes).
"""
from dataclasses import dataclass, field

import numpy as np
import matplotlib.pyplot as plt

from .feed import msl_width
from .sr_subarray import SRSubArray, Section, check_sr_phasing  # noqa: F401

RING_ORDER = ('BL', 'TL', 'TR', 'BR')          # taps along the ring, input first

# Ring retuned for the real patch loads. The patches-alone 4-port run
# (patch_ports_openems.py, L 3.108) gave ~37+j6 Ω active impedance at the transformer
# ends instead of 50 Ω, which starved the ring end (BR −9 dB). Ring segments, tap
# transformers and input section re-solved with the circuit model loaded by the
# measured coupled patch matrix, impedances limited to 35..95 Ω (0.1 mm lines).
# v1 (2026-11-30): 35/43.1/45.1, taps 78.6/95/65.2, input 36.6.
# v2 (2026-12-01): circuit calibrated on the feed-alone full-wave run of v1 (mesh-fixed,
# 5400df6): fitted per-segment excess +7/−15/+6° and tap impedance factors
# 0.90/0.74/0.91 (narrow taps behave lower-Z than drawn), then re-solved. Calibrated
# prediction at f0: shares −5.5/−5.3/−6.9/−6.7 dB (v1: −5.2/−4.6/−7.1/−8.2).
# v3 (2026-12-01): input section only, from the full-wave Zin of v2 (61+j18 Ω at f0,
# max −13.8 dB in band): de-embedded to the ring node, re-matched with one section
# 37.5 Ω x 2.356 mm (~118°). Ideal-line prediction ≤ −30 dB in 24.0-24.25 GHz.
# v3 not verified in full-wave yet: pass z_in=37.5, len_in=2.356 to try it.
ZACT_TUNED = dict(z_seg=(35.6, 38.3, 45.3), z_tap=(95.0, 95.0, 72.6), z_in=35.0)   # v2


def ring_impedances(z_seg=(40.0, 48.0, 62.0), z_patch=50.0, z0=50.0):
    """Equal 4-way split of the series ring.

    z_seg : impedances of the three λ/4 ring segments (S→W, W→N, N→E).
    Returns (z_input_transformer, [tap transformer impedances for taps 1..3]).
    Tap 4 (ring end) loads the ring directly with the patch line z_patch.
    """
    z1, z2, z3 = z_seg
    zd = z_patch                               # node 4 = last patch line
    zd3 = z3 ** 2 / zd                         # seen from node 3 down the ring
    r3 = zd3                                   # 1:1 at node 3
    n3 = zd3 / 2
    zd2 = z2 ** 2 / n3
    r2 = 2 * zd2                               # 1:2 at node 2
    n2 = 1 / (1 / zd2 + 1 / r2)
    zd1 = z1 ** 2 / n2
    r1 = 3 * zd1                               # 1:3 at node 1
    n1 = 1 / (1 / zd1 + 1 / r1)
    z_in = np.sqrt(z0 * n1)
    taps = [np.sqrt(z_patch * r) for r in (r1, r2, r3)]
    return float(z_in), [float(t) for t in taps]


def arc_tap(te, v, jog, R):
    """Tap that meets a line end ``te`` (arriving along unit ``v``) through one arc.
    The tap leg runs perpendicular to v, offset by ``jog`` from te, from the point
    where it crosses the ring circle (radius R). Returns (P on ring, corner C, leg dir)."""
    c = te - v * jog
    a = np.array([-v[1], v[0]])
    a = a if np.dot(a, c) > 0 else -a                    # leg points away from the ring
    ac = np.dot(a, c)
    s = ac - np.sqrt(ac ** 2 - np.dot(c, c) + R ** 2)
    return c - a * s, c, a


def ring_arc(R, a0, a1, n):
    """Points of a circular arc from angle a0 to a1, with two very short end chords
    so that the outline's end cuts are square to the true tangent."""
    e = (a1 - a0) * 1e-3
    t = np.r_[a0, a0 + e, np.linspace(a0, a1, n + 1)[1:-1], a1 - e, a1]
    return np.c_[R * np.cos(t), R * np.sin(t)]


def cw_tangent(p):
    """Unit tangent of a circle centred at the origin, clockwise, at point p."""
    ang = np.arctan2(p[1], p[0])
    return np.array([np.sin(ang), -np.cos(ang)])


def ring_end_route(p, te, v, a, r_end, s_end=0.05, margin=0.02):
    """Corner polyline + radii for the line leaving the END of a clockwise ring at p:
    it starts tangent to the ring, turns onto a leg parallel to ``a`` and then into
    te along ``v`` (no 90° corner at the ring end)."""
    tng = cw_tangent(p)
    turn = np.arccos(np.clip(np.dot(tng, a), -1, 1))
    u = -v                                                # from te back along the axis
    t = r_end * np.tan(turn / 2)                          # arc start → corner → arc end
    off = np.dot(p - te, u) + (t + margin) * np.dot(tng, u)
    c = te + u * off
    s1, _ = np.linalg.solve(np.array([tng, -a]).T, c - p)
    return [p, p + tng * s1, c, te], [r_end, off - s_end]


def tangent_entry(node, start, r_max, s_min):
    """Corner polyline + radius for a line that runs straight from ``start`` (along
    y) and enters the ring node tangent to the ring, in the clockwise direction."""
    tin = -cw_tangent(node)                               # backwards along the ring
    l_k = (start[0] - node[0]) / tin[0]
    k = node + tin * l_k
    h_in = (k - start) / np.linalg.norm(k - start)
    turn = np.arccos(np.clip(np.dot(h_in, -tin), -1, 1))
    r = min(r_max, (l_k - s_min) / np.tan(turn / 2))
    return [np.asarray(start, float), k, node], r


@dataclass
class RingSRSubArray(SRSubArray):
    z_seg: tuple = None             # ring λ/4 segments (None → tuned set, see `loads`)
    loads: str = 'zact'             # 'zact': ZACT_TUNED for unset z_seg/z_tap/z_in;
                                    # '50': equal-split design for matched 50 Ω loads
    x_in: float = None              # x of the 50 Ω input line (None → 1.0, or auto with arcs)
    n_arc: int = 24                 # points per ring arc
    ring_r: float = None            # None → arcs of (90° − ring_excess_deg) of mean line
    ring_excess_deg: float = None   # extra phase per ring segment from the tap junctions
                                    # (None → 9° with arc_bends, measured; 0 otherwise)
    z_in: float = None              # input section impedance (None → ring_impedances() value)
    z_tap: tuple = None             # tap λ/4 impedances (None → ring_impedances() for 50 Ω loads)
    len_in: float = None            # its length, mm (None → λg/4)
    arc_bends: bool = True          # curved routing (no 90° corners); False → old straight taps
    r_bend: float = 0.5             # 50 Ω arc into each patch transformer, mm (≈1.4 W)
    s_bend: float = 0.1             # straight 50 Ω run between that arc and the 94 Ω step
    r_end: float = 0.3              # arc that turns the ring end into the BR line
    r_in: float = 0.6               # arc of the input line (upper limit; set by the room)
    s_in: float = 0.05              # straight input run into the first node
    sections: list = field(default_factory=list, repr=False)

    def __post_init__(self):
        super().__post_init__()
        if self.loads == 'zact':
            for k, v in ZACT_TUNED.items():
                if getattr(self, k) is None:
                    setattr(self, k, v)
        elif self.z_seg is None:
            self.z_seg = (40.0, 48.0, 62.0)
        self.z_in_t, self.z_taps = ring_impedances(self.z_seg)
        if self.z_in is not None:       # full-wave correction of the input match
            self.z_in_t = self.z_in
        if self.z_tap is not None:      # retuned for the real (active) patch loads
            self.z_taps = [float(z) for z in self.z_tap]
        self.w_seg = [msl_width(z, self.h, self.eps_r) for z in self.z_seg]
        self.w_taps = [msl_width(z, self.h, self.eps_r) for z in self.z_taps]
        self.w_in_t = msl_width(self.z_in_t, self.h, self.eps_r)
        if self.ring_excess_deg is None:
            # feed-alone 5-port full-wave (2026-11-30): with plain λg/4 arcs every ring
            # segment came out ~9-10° long (tap-junction loading). R 1.05 mm zeroed it.
            self.ring_excess_deg = 9.0 if self.arc_bends else 0.0
        if self.ring_r is None:
            q = np.mean([self.qlen(w) for w in self.w_seg])
            self.ring_r = 2 * q / np.pi * (90.0 - self.ring_excess_deg) / 90.0
        self.node_ext = {}

    # ---- curved routing ---------------------------------------------------------
    def arc_taps(self):
        """Tap geometry for curved routing. Every tap leg runs perpendicular to its
        patch transformer, offset by jog = r_bend + s_bend from the transformer end,
        so that one 50 Ω arc turns it into the transformer axis and the 50 → 94 Ω
        step sits on a straight run. The leg meets the ring where it crosses the
        ring circle; the four legs are 90° rotated copies, so the ring arcs stay
        exactly 90° (λg/4) apart. Returns {name: (P on ring, corner C, te, leg dir)}."""
        out = {}
        for n in RING_ORDER:
            fp, te = self.feed_points(n)
            v = (fp - te) / np.linalg.norm(fp - te)          # towards the patch
            p, c, a = arc_tap(te, v, self.r_bend + self.s_bend, self.ring_r)
            out[n] = (p, c, te, a)
        return out

    # ---------------------------------------------------------------------------
    def tap_points(self):
        """Ring tap points, in ring order. Each sits on the axis line of its
        patch-transformer end (which is offset by ±(L/2 + lt − d/2) from the axis)."""
        ends = {n: self.feed_points(n)[1] for n in RING_ORDER}
        R = self.ring_r
        return {'BL': np.array([ends['BL'][0], -R]), 'TL': np.array([-R, ends['TL'][1]]),
                'TR': np.array([ends['TR'][0], R]), 'BR': np.array([R, ends['BR'][1]])}, ends

    def build(self, verbose=False):
        if self.arc_bends:
            return self._build_arcs(verbose)
        tp, ends = self.tap_points()
        Rc = np.hypot(self.ring_r, tp['BL'][0])        # circle through all four taps
        ang = {n: np.arctan2(*tp[n][::-1]) for n in RING_ORDER}
        S = []
        # ring arcs, clockwise (decreasing angle): BL → TL → TR → BR
        seq = list(RING_ORDER)
        for k in range(3):
            a0, a1 = ang[seq[k]], ang[seq[k + 1]]
            if a1 >= a0:
                a1 -= 2 * np.pi
            t = np.linspace(a0, a1, self.n_arc + 1)
            pts = np.c_[Rc * np.cos(t), Rc * np.sin(t)]
            S.append(Section(pts, self.z_seg[k], self.w_seg[k], 'ring%d' % (k + 1)))
        # taps: from the ring point straight out to the patch-transformer end
        for k, n in enumerate(seq):
            p0, p1 = tp[n], ends[n]
            u = (p1 - p0) / np.linalg.norm(p1 - p0)
            if k < 3:
                q = self.qlen(self.w_taps[k])
                pm = p0 + u * q
                S.append(Section(np.array([p0, pm]), self.z_taps[k], self.w_taps[k], n + '_tapq'))
                S.append(Section(np.array([pm, p1]), 50.0, self.w50, n + '_50'))
            else:
                S.append(Section(np.array([p0, p1]), 50.0, self.w50, n + '_50'))
        # input: from below at x_in, turn west into the first tap node (BL point)
        node = tp['BL']
        y_in0 = -(self.d / 2 + self.L / 2 + 1.0)
        x_in = 1.0 if self.x_in is None else self.x_in
        inp = np.array([(x_in, y_in0), (x_in, node[1]), node])
        L_in = Section(inp, 0, 0, '').length
        from .sr_subarray import split_polyline
        rest, t = split_polyline(inp, L_in - (self.len_in or self.qlen(self.w_in_t)))
        S.append(Section(rest, 50.0, self.w50, 'input_50'))
        S.append(Section(t, self.z_in_t, self.w_in_t, 'input_q'))
        for n in ('BL', 'BR', 'TR', 'TL'):
            fp, te = self.feed_points(n)
            S.append(Section(np.array([fp, te]), self.z_t, self.wt, n + '_xfmr'))
        self.sections = S
        self.nodes = {'in': node, **{n: tp[n] for n in seq[1:]}}
        self.input_point = inp[0]
        # the input transformer ends on the ring centreline; taps start there too:
        # extend both by half the ring width so the metal overlaps cleanly
        self.node_ext = {'input_q': self.w_seg[0] / 2}
        self._x1, self._m = 0.0, 0.0
        if verbose:
            print('ring radius %.3f mm, segments %s Ω, taps %s Ω, input λ/4 %.1f Ω'
                  % (Rc, self.z_seg, [round(z, 1) for z in self.z_taps], self.z_in_t))
        return self

    def _build_arcs(self, verbose=False):
        from .mitre import fillet_polyline
        from .sr_subarray import split_polyline
        R = self.ring_r
        taps = self.arc_taps()
        ang = {n: np.arctan2(taps[n][0][1], taps[n][0][0]) for n in RING_ORDER}
        seq = list(RING_ORDER)
        S = []
        n_arc = 10
        for k in range(3):                                   # ring, clockwise
            a0, a1 = ang[seq[k]], ang[seq[k + 1]]
            if a1 >= a0:
                a1 -= 2 * np.pi
            S.append(Section(ring_arc(R, a0, a1, self.n_arc), self.z_seg[k], self.w_seg[k],
                             'ring%d' % (k + 1)))
        for k, n in enumerate(seq[:3]):                      # taps 1..3: P → C → te
            p, c, te, a = taps[n]
            q = self.qlen(self.w_taps[k])
            pm = p + a * q
            S.append(Section(np.array([p, pm]), self.z_taps[k], self.w_taps[k], n + '_tapq'))
            S.append(Section(fillet_polyline([pm, c, te], self.r_bend, n_arc), 50.0, self.w50,
                             n + '_50'))
        # tap 4 = ring end: leave tangent to the ring, one arc onto a (slightly
        # lowered) leg, one arc into the transformer
        p, c, te, a = taps['BR']
        fp, _ = self.feed_points('BR')
        pts, radii = ring_end_route(p, te, (fp - te) / np.linalg.norm(fp - te), a, self.r_end,
                                    0.5 * self.s_bend)
        self.r_bend_end = radii[1]
        S.append(Section(fillet_polyline(pts, radii, n_arc), 50.0, self.w50, 'BR_50'))
        # input: up from the board edge, one arc, then tangent to the ring into node 1
        node = taps['BL'][0]
        # default x: as far from node 1 as the BR patch clearance allows
        x_in = self.x_in if self.x_in is not None else \
            self.d / 2 - self.L / 2 - self.clear - self.w50 / 2
        y_in0 = -(self.d / 2 + self.L / 2 + 1.0)
        pts, self.r_in_eff = tangent_entry(node, (x_in, y_in0), self.r_in, self.s_in)
        inp = fillet_polyline(pts, self.r_in_eff, 16)
        L_in = Section(inp, 0, 0, '').length
        rest, t = split_polyline(inp, L_in - (self.len_in or self.qlen(self.w_in_t)))
        S.append(Section(rest, 50.0, self.w50, 'input_50'))
        S.append(Section(t, self.z_in_t, self.w_in_t, 'input_q'))
        for n in ('BL', 'BR', 'TR', 'TL'):
            fp, te = self.feed_points(n)
            S.append(Section(np.array([fp, te]), self.z_t, self.wt, n + '_xfmr'))
        self.sections = S
        self.nodes = {'in': node, **{n: taps[n][0] for n in seq[1:]}}
        self.input_point = inp[0]
        self.node_ext = {'input_q': 0.0}        # the input arrives tangent: no overlap needed
        self._x1, self._m = 0.0, 0.0
        if verbose:
            print('ring R %.3f mm, taps at %s deg, x_in %.3f (arc r %.2f), BR end arcs r %.2f / '
                  '%.2f mm' % (R, [round(float(np.rad2deg(ang[n])), 1) for n in seq], x_in,
                               self.r_in_eff, self.r_end, self.r_bend_end))
        return self

    # ---------------------------------------------------------------------------
    def phase_from_input(self, f=None):
        """Electrical length (deg) from the first ring node to each patch edge."""
        if f is not None:
            sub = RingSRSubArray(f0=f, d=self.d, L=self.L, lt=self.lt, z_t=self.z_t,
                                 z_seg=self.z_seg, arc_bends=self.arc_bends,
                                 ring_excess_deg=self.ring_excess_deg * f / self.f0)
            sub.sections = self.sections
            return sub.phase_from_input()
        by = {s.name: s for s in self.sections}
        out, acc = {}, 0.0
        for k, n in enumerate(RING_ORDER):
            if k > 0:
                r = by['ring%d' % k]
                acc += self.beta(r.width) * r.length + np.deg2rad(self.ring_excess_deg)
            tap = [by[n + '_tapq']] if k < 3 else []
            tap += [by[n + '_50'], by[n + '_xfmr']]
            out[n] = np.rad2deg(acc + sum(self.beta(s.width) * s.length for s in tap))
        return out

    def phase_errors(self, f=None):
        ph = self.phase_from_input(f)
        ref = ph['BL']
        return {n: (ph[n] - ref - 90 * k + 180) % 360 - 180 for k, n in enumerate(RING_ORDER)}

    def array_ar(self, f=None, element_ar_db=3.0):
        ph = self.phase_from_input(f)
        rel = {n: ph[n] - ph['TL'] for n in ph}             # any common reference works
        co, x = check_sr_phasing(self, rel, element_ar_db=element_ar_db)
        return 20 * np.log10((co + x) / (co - x))

    # ---------------------------------------------------------------------------
    def circuit(self, f, z_patch=50.0):
        """ABCD model of the ring. Returns (S11, V) with V the complex voltages at the
        four transformer ends (ring order). z_patch: load at each transformer end,
        one value for all or one per tap (e.g. full-wave active impedances)."""
        zl = np.broadcast_to(np.asarray(z_patch, complex), (4,))
        by = {s.name: s for s in self.sections}

        def abcd(sec):
            th = (self.beta(sec.width) * sec.length +
                  (np.deg2rad(self.ring_excess_deg) if sec.name.startswith('ring') else 0)) * f / self.f0
            z = sec.z
            return np.array([[np.cos(th), 1j * z * np.sin(th)], [1j * np.sin(th) / z, np.cos(th)]])

        def through(secs, zl):
            m = np.eye(2)
            for s in secs:
                m = m @ abcd(s)
            zin = (m[0, 0] * zl + m[0, 1]) / (m[1, 0] * zl + m[1, 1])
            return zin, 1 / (m[0, 0] + m[0, 1] / zl)   # V_load / V_in

        taps = []
        for k, n in enumerate(RING_ORDER):
            secs = ([by[n + '_tapq']] if k < 3 else []) + [by[n + '_50']]
            taps.append(through(secs, zl[k]))
        zn = [None] * 4
        tr = [None] * 3
        zn[3] = taps[3][0]
        for k in (2, 1, 0):
            zd, tr[k] = through([by['ring%d' % (k + 1)]], zn[k + 1])
            zn[k] = 1 / (1 / zd + 1 / taps[k][0])
        zi, tin = through([by['input_q']], zn[0])
        g = (zi - 50) / (zi + 50)
        v = tin * (1 + g)
        out = []
        for k in range(4):
            out.append(v * taps[k][1])
            if k < 3:
                v = v * tr[k]
        return g, np.array(out)

    # ---------------------------------------------------------------------------
    def plot(self, ax=None, out_path=None, annotate=True):
        if ax is None:
            _, ax = plt.subplots(figsize=(8, 8), num='Ring SR sub-array', clear=True)
        zs = sorted({round(s.z, 1) for s in self.sections})
        cmap = plt.get_cmap('viridis', len(zs))
        col = {z: cmap(i) for i, z in enumerate(zs)}
        col[50.0] = '#7a5c12'
        col[round(self.z_t, 1)] = '#b03a2e'
        delay = {n: k for k, n in enumerate(RING_ORDER)}
        for n, c, r, _ in self.elements:
            px, py = self.patch_outline(c, r)
            ax.fill(px, py, color='#c8a24a', ec='k', lw=0.6, zorder=2)
            if annotate:
                ax.text(*c, '%s\nrot %d°\nring tap %d (%d°)' % (n, r, delay[n] + 1, 90 * delay[n]),
                        ha='center', va='center', fontsize=7.5, zorder=5)
        for s in self.sections:
            ax.plot(s.pts[:, 0], s.pts[:, 1], color=col[round(s.z, 1)],
                    lw=max(s.width * 13, 0.8), solid_capstyle='butt', zorder=3)
        for z in zs:
            ax.plot([], [], color=col[z], lw=3, label='%.1f Ω' % z)
        ax.set_xlim(-self.d, self.d)
        ax.set_ylim(-self.d - 0.5, self.d)
        ax.set_aspect('equal')
        ax.grid(alpha=0.2)
        ax.legend(loc='upper left', fontsize=7.5, framealpha=0.95, ncol=2)
        ax.set_xlabel('x (mm)')
        ax.set_ylabel('y (mm)')
        ax.set_title('2×2 SR sub-array, series ring feed, d = %.2f mm, %s' % (self.d, self.hand),
                     fontsize=10)
        if out_path:
            ax.figure.savefig(out_path, dpi=160)
        return ax
