# -*- coding: utf-8 -*-
"""RF launch of the BGT24LTR11N16 (pin 3 RX / pin 11 TX): pad -> matching -> line.

Why: the datasheet (Tab. 4/5) gives Z_TXOUT = Z_RXIN = 50 ohm only *including* the
matching structures of UG133248 Fig. 13, drawn for 0.254 mm RO4350B. The bare pin
impedance is not published. Two uses of the same model:

  1. ``ug_tx`` / ``ug_rx``: the Infineon structure on 0.254 mm, ended in its 50 ohm
     line. The impedance seen from the pin, Z_s, is the conjugate of the chip
     impedance if the structure matches the chip (that is what the datasheet says):
     Z_chip = conj(Z_s(f0)).
  2. ``board_tx`` / ``board_rx``: our launch on 0.168 mm (4L-H01): pad -> taper ->
     two line sections -> 50 ohm GCPW with via fence -> 0.35 mm microstrip of the
     array input. Figure of merit: the power-wave reflection seen by the chip,
     Gamma = (Z_in - conj(Z_chip)) / (Z_in + Z_chip).

UG133248 Fig. 13 dimensions (um): taper 300 -> 600 x 950 at the pin, then
TX 600 x 1300 + 1100 x 1290, RX 600 x 1100 + 1100 x 1300, then W50 = 520.
The order of the sections is read from the figure labels; a transmission-line
model with this order gives Z_s = 118+j8 (TX) and 110+j41 ohm (RX), matching an
independent ADS result on the Infineon forum (116+j0 / 112+j34.5).

Package side, identical in all cases so that it cancels between 1. and 2.: the
signal pad 0.25 x 0.25 with a lumped port to ground under it (the chip), the two
neighbouring GND pads (0.5 mm pitch) with a via in pad, and the exposed pad
1.5 x 1.5 with four vias.

Frame: x along the line, pad centre at x = 0, chip centre at x = -1.05; substrate
z = 0 .. h, ground plane z = 0 (PEC boundary below).
"""
import os
from dataclasses import dataclass, field

import numpy as np

from .geometry import Substrate, graded_lines
from .model import SimSettings

PAD, PITCH, ROW, EP = 0.25, 0.5, 1.05, 1.5
CHIP_HALF = 1.2                    # package body half size


@dataclass
class Launch:
    """Line from the pad edge (x = PAD/2) outwards.

    sections: list of (w_start, w_end, length) in mm, linear taper if w_start != w_end.
    gcpw_len: 50 ohm GCPW after the sections (0 = none); then ``w_out`` into the PML.
    pour: True = L1 GND pour beside the line (gap ``gap_match`` along the sections,
    ``gap`` along the GCPW), stitched by two via rows at +-fence_dy, pitch fence_pitch.
    pour_overlap: how far the pour runs past the end of the GCPW (mm, board: +0.5).
    """
    name: str = 'board_tx'
    h: float = 0.168
    sections: list = field(default_factory=lambda: [(0.25, 0.222, 0.182), (0.222, 0.222, 1.601),
                                                    (0.462, 0.462, 1.860)])
    gcpw_w: float = 0.315
    gcpw_len: float = 1.38
    w_out: float = 0.35
    out_len: float = 2.0           # visible length of the output line before the PML
    pour: bool = True
    gap: float = 0.185
    gap_match: float = 0.35
    pour_x0: float = 0.45          # pour starts here (package edge at x = 0.15)
    pour_overlap: float = 0.5
    fence_dy: float = 0.9
    fence_pitch: float = 0.8
    via: float = 0.22              # square PEC column ~ 0.25 mm drill
    gnd_pad_via: float = 0.15

    # ---------------------------------------------------------------- outline
    def outline(self):
        """Breakpoints (x, half-width) of the signal copper, pad edge to output."""
        x = PAD / 2
        pts = [(x, PAD / 2)]
        for w0, w1, L in self.sections:
            pts += [(x, w0 / 2), (x + L, w1 / 2)]
            x += L
        self.x_match_end = x
        if self.gcpw_len > 0:
            pts += [(x, self.gcpw_w / 2), (x + self.gcpw_len, self.gcpw_w / 2)]
            x += self.gcpw_len
        self.x_transition = x
        pts += [(x, self.w_out / 2), (x + self.out_len, self.w_out / 2)]
        self.x_end = x + self.out_len
        return pts

    def signal_polygon(self, x_far):
        pts = self.outline()
        pts[-1] = (x_far, pts[-1][1])
        top = [(px, hw) for px, hw in pts]
        bot = [(px, -hw) for px, hw in reversed(pts)]
        return top + bot

    def pour_polygons(self, y_edge):
        """Two pour polygons (y > 0 and mirrored): edge = line half-width + gap, from
        pour_x0 to pour_overlap past the end of the GCPW."""
        if not self.pour:
            return []
        pts = self.outline()
        n_match = 1 + 2 * len(self.sections)          # outline points of pad + sections
        edge = [(px, hw + (self.gap_match if i < n_match else self.gap))
                for i, (px, hw) in enumerate(pts)]
        x0, x1 = self.pour_x0, self.x_transition + self.pour_overlap

        def at(x):                                    # edge height on the first segment at x
            for (xa, ya), (xb, yb) in zip(edge, edge[1:]):
                if xa - 1e-9 <= x <= xb + 1e-9 and xb > xa:
                    return ya + (yb - ya) * (x - xa) / (xb - xa)
            return edge[-1][1]
        prof = [(x0, at(x0))] + [(x, y) for x, y in edge if x0 < x < x1] + [(x1, at(x1))]
        top = prof + [(x1, y_edge), (x0, y_edge)]
        return [top, [(px, -py) for px, py in top]]

    def fence(self):
        if not self.pour:
            return []
        x_stop = self.x_transition + self.pour_overlap - 0.25
        xs = np.arange(self.pour_x0 + 0.3, x_stop + 1e-9, self.fence_pitch)
        return [(x, s * self.fence_dy) for x in xs for s in (-1, 1)]

    def package(self):
        """Pads (cx, cy, size, grounded) and via columns (x, y, size) of the package side."""
        pads = [(0.0, 0.0, PAD, False), (0.0, PITCH, PAD, True), (0.0, -PITCH, PAD, True)]
        ep = (-ROW, 0.0, EP, True)
        vias = [(0.0, PITCH, self.gnd_pad_via), (0.0, -PITCH, self.gnd_pad_via)]
        vias += [(-ROW + dx, dy, 0.22) for dx in (-0.4, 0.4) for dy in (-0.4, 0.4)]
        return pads, ep, vias


def ug133248(port='TX'):
    """Infineon evaluation-board structure, 0.254 mm RO4350B, microstrip (no pour)."""
    s2 = {'TX': [(0.6, 0.6, 1.30), (1.1, 1.1, 1.29)],
          'RX': [(0.6, 0.6, 1.10), (1.1, 1.1, 1.30)]}[port]
    return Launch(name='ug_%s' % port.lower(), h=0.254, sections=[(0.30, 0.60, 0.95)] + s2,
                  gcpw_len=0.0, w_out=0.52, out_len=2.5, pour=False)


# circuit-model starting points (antenna/openems/chip_launch_24ghz.py --circuit), w >= 0.15 mm,
# worst case over etch +-20 um and Dk +-0.05; board distance pad edge -> array port = 5.02 mm
BOARD_SECTIONS = {
    'TX': [(0.25, 0.222, 0.182), (0.222, 0.222, 1.601), (0.462, 0.462, 1.860)],
    'RX': [(0.25, 0.198, 0.289), (0.198, 0.198, 1.090), (0.483, 0.483, 2.343)],
}
PAD_TO_PORT = 5.02


def board(port='TX', sections=None):
    sec = sections or BOARD_SECTIONS[port]
    L = sum(s[2] for s in sec)
    return Launch(name='board_%s' % port.lower(), sections=sec,
                  gcpw_len=max(0.0, PAD_TO_PORT - PAD / 2 - L))


def board_bare(port='TX'):
    """What the board has today (75b2664): 0.25 x 0.45 launch, then GCPW to the port."""
    return Launch(name='bare_%s' % port.lower(), sections=[(0.25, 0.25, 0.45)],
                  gcpw_len=PAD_TO_PORT - PAD / 2 - 0.45, gap_match=0.185)


class ChipLaunchModel:
    def __init__(self, launch, settings=None, sim_path=None):
        self.L = launch
        self.sub = Substrate(h=launch.h)
        self.cfg = settings or SimSettings(end_criteria=1e-5, patch_res=0.03, sub_cells_z=4)
        self.sim_path = sim_path or os.path.join(os.path.expanduser('~'), 'openEMS_sims',
                                                 'chip_launch', launch.name)
        self.port = None

    def extent(self):
        c, L = self.cfg, self.L
        L.outline()
        pml = c.pml_cells * c.air_res
        x0 = -ROW - EP / 2 - 1.0
        x1 = L.x_end + pml
        y = 2.0
        return x0 - pml, x1, -y - pml, y + pml, y

    def build(self):
        from CSXCAD import ContinuousStructure
        from openEMS import openEMS

        L, s, c = self.L, self.sub, self.cfg
        X0, X1, Y0, Y1, y_in = self.extent()
        z_top = s.h + 2.5 + c.pml_cells * c.air_res
        fdtd = openEMS(NrTS=c.max_timesteps, EndCriteria=c.end_criteria)
        fdtd.SetGaussExcite(c.f0, c.fc)
        fdtd.SetBoundaryCond(['PML_%d' % c.pml_cells] * 4 + ['PEC', 'PML_%d' % c.pml_cells])
        csx = ContinuousStructure()
        fdtd.SetCSX(csx)
        mesh = csx.GetGrid()
        mesh.SetDeltaUnit(c.unit)

        sub = csx.AddMaterial(s.name, epsilon=s.eps_r, kappa=s.kappa(c.f0, 8.854187817e-12))
        sub.AddBox([X0, Y0, 0], [X1, Y1, s.h], priority=0)
        cu = csx.AddMetal('copper')
        sig = _dedup(L.signal_polygon(X1))
        cu.AddPolygon([[p[0] for p in sig], [p[1] for p in sig]], norm_dir='z',
                      elevation=s.h, priority=10)
        for poly in map(_dedup, L.pour_polygons(Y1)):
            cu.AddPolygon([[p[0] for p in poly], [p[1] for p in poly]], norm_dir='z',
                          elevation=s.h, priority=10)
        pads, ep, vias = L.package()
        for cx, cy, a, _ in pads + [ep]:
            cu.AddBox([cx - a / 2, cy - a / 2, s.h], [cx + a / 2, cy + a / 2, s.h], priority=10)
        for vx, vy, a in vias + [(x, y, L.via) for x, y in L.fence()]:
            cu.AddBox([vx - a / 2, vy - a / 2, 0], [vx + a / 2, vy + a / 2, s.h], priority=10)
        # the chip: lumped port from ground to the signal pad
        self.port = fdtd.AddLumpedPort(1, 50, [-PAD / 2, -PAD / 2, 0], [PAD / 2, PAD / 2, s.h],
                                       'z', excite=1.0, priority=5)

        # mesh: every copper edge on a line, fine across the narrow lines
        fine = c.patch_res
        xs = [X0, X1, -ROW - EP / 2, -ROW + EP / 2, -PAD / 2, PAD / 2]
        ys = [Y0, Y1, 0.0]
        for px, hw in L.outline():
            xs.append(px)
            ys += [hw, -hw]
        for poly in L.pour_polygons(y_in):
            for px, py in poly:
                xs.append(px)
                if abs(py) < y_in - 1e-6:
                    ys.append(py)
        for cx, cy, a, _ in pads + [ep]:
            xs += [cx - a / 2, cx + a / 2]
            ys += [cy - a / 2, cy + a / 2]
        for vx, vy, a in vias + [(x, y, L.via) for x, y in L.fence()]:
            xs += [vx - a / 2, vx + a / 2]
            ys += [vy - a / 2, vy + a / 2]
        xs = np.unique(np.round(xs, 4))
        ys = np.unique(np.round(ys, 4))
        x_in = xs[(xs > -ROW - EP / 2 - 0.01) & (xs < L.x_end + 0.01)]
        y_core = ys[(ys >= -1.2) & (ys <= 1.2)]
        mesh.AddLine('x', graded_lines(x_in, 0.05))
        mesh.AddLine('x', [X0, X1])
        mesh.AddLine('y', graded_lines(y_core, fine))
        mesh.AddLine('y', ys)
        mesh.AddLine('z', np.linspace(0, s.h, c.sub_cells_z + 1))
        mesh.AddLine('z', [z_top])
        for d, r in (('x', c.sub_res(s.eps_r)), ('y', c.sub_res(s.eps_r)), ('z', c.air_res)):
            mesh.SmoothMeshLines(d, r, c.growth)
        self.fdtd, self.csx, self.mesh = fdtd, csx, mesh
        n = [len(mesh.GetLines(d)) for d in 'xyz']
        print('%s: h %.3f mm, mesh %d x %d x %d = %.2f M cells'
              % (L.name, s.h, *n, np.prod(n) / 1e6))
        os.makedirs(self.sim_path, exist_ok=True)
        csx.Write2XML(os.path.join(self.sim_path, 'model.xml'))
        return self

    def run(self, **kw):
        kw.setdefault('verbose', 1)
        self.fdtd.Run(self.sim_path, cleanup=True, **kw)

    def zin(self, span=1.0e9, n=201):
        f = np.linspace(self.cfg.f0 - span, self.cfg.f0 + span, n)
        self.port.CalcPort(self.sim_path, f, ref_impedance=50)
        return f, self.port.uf_tot / self.port.if_tot


def _dedup(poly):
    out = []
    for p in poly:
        if not out or abs(p[0] - out[-1][0]) > 1e-9 or abs(p[1] - out[-1][1]) > 1e-9:
            out.append(p)
    return out


def gamma_chip(z_in, z_chip):
    """Power-wave reflection seen by a source of impedance z_chip."""
    return (z_in - np.conj(z_chip)) / (z_in + z_chip)


def plot_geometry(launch, out_path=None, ax=None):
    import matplotlib.pyplot as plt
    L = launch
    L.outline()
    if ax is None:
        fig, ax = plt.subplots(figsize=(9, 3.6), num=L.name, clear=True)
    cu, gnd = '#c8a24a', '#9aa7b0'
    sig = L.signal_polygon(L.x_end)
    ax.add_patch(plt.Polygon(sig, color=cu, lw=0))
    for poly in L.pour_polygons(1.6):
        ax.add_patch(plt.Polygon(poly, color=gnd, lw=0))
    pads, ep, vias = L.package()
    for cx, cy, a, g in pads + [ep]:
        ax.add_patch(plt.Rectangle((cx - a / 2, cy - a / 2), a, a, color=gnd if g else cu, lw=0))
    ax.add_patch(plt.Rectangle((-ROW - CHIP_HALF, -CHIP_HALF), 2 * CHIP_HALF, 2 * CHIP_HALF,
                               fill=False, ls='--', color='0.4', lw=0.8))
    for vx, vy, a in vias + [(x, y, L.via) for x, y in L.fence()]:
        ax.add_patch(plt.Circle((vx, vy), a / 2 * 1.13, color='k'))
    ax.axvline(L.x_transition, color='C3', ls=':', lw=1)
    ax.text(L.x_transition, 1.45, ' array port (MSL %.2f)' % L.w_out, fontsize=7, color='C3')
    x = PAD / 2
    for w0, w1, ln in L.sections:
        ax.text(x + ln / 2, -1.45, '%.3f→%.3f\n×%.3f' % (w0, w1, ln) if w0 != w1
                else '%.3f\n×%.3f' % (w0, ln), ha='center', fontsize=6.5)
        x += ln
    ax.set_xlim(-ROW - CHIP_HALF - 0.2, L.x_end)
    ax.set_ylim(-1.7, 1.7)
    ax.set_aspect('equal')
    ax.set_xlabel('x (mm), pad centre at 0')
    ax.set_title('%s on %.3f mm RO4350B' % (L.name, L.h), fontsize=9)
    if out_path:
        ax.figure.savefig(out_path, dpi=160, bbox_inches='tight')
    return ax
