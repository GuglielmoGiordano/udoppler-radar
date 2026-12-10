# -*- coding: utf-8 -*-
"""Full-wave openEMS model of the 2x2 sequentially rotated sub-array.

The geometry comes straight from ``SRSubArray`` (same lines, same patches), so
the layout that passed the circuit-level phase check and the DRC is the one that
gets simulated:

    sr = SRSubArray()                     # d = 7.5 mm, tuned 33 Ω × 1.95 mm T at M
    m = SRSubArrayModel(sr).build()
    m.run()
    s11 = m.s11()                         # reference plane: input of the 33 Ω transformer line
    ar = m.axial_ratio(s11); pat = m.pattern(s11)

Differences from the single-patch EdgeFedPatchModel:
  * the input MSL port sits at the board edge and is terminated in 50 Ω
    (Feed_R), so the line does not need to run into the PML;
  * the substrate stays finite and the NF2FF box is placed explicitly in the air
    around the board. Nothing crosses the box, so radiation efficiency is valid
    (this was the bug in the edge-fed single-patch model);
  * mesh lines on every metal edge, merged when closer than ``min_cell`` so no
    sliver cell drags the timestep down.
"""
import os

import numpy as np
import matplotlib.pyplot as plt

from .geometry import CPPatch, Substrate, graded_lines
from .model import PatchModel, SimSettings, EPS0
from .results import S11Result
from .sr_subarray import SRSubArray
from . import mitre


def merge_lines(lines, tol, keep=()):
    """Sorted unique lines, dropping any line closer than ``tol`` to one already kept.

    ``keep``: lines that must survive (strip edges). They are placed first (merged
    only below tol/3) and the other lines fill in around them. Without this a
    0.1 mm strip next to a curved run could lose both edges to the arc vertices
    and vanish from the FDTD grid (the 95 Ω TL tap did, 2026-12-01)."""
    keep = np.sort(np.round(np.asarray(keep, float), 6))
    out = []
    for x in keep:
        if not out or x - out[-1] >= tol / 3:
            out.append(x)
    xs = np.sort(np.round(np.asarray(lines, float), 6))
    if not out:
        out = [xs[0]]
    for x in xs:
        k = np.searchsorted(out, x)
        if (k == 0 or x - out[k - 1] >= tol) and (k == len(out) or out[k] - x >= tol):
            out.insert(k, x)
    return np.array(out)


def strip_edges(boxes, axis):
    """Edges across the narrow side of each straight box (x for vertical strips,
    y for horizontal ones), for ``merge_lines(keep=...)``."""
    out = []
    for x0, y0, x1, y1 in boxes:
        vert = (y1 - y0) >= (x1 - x0)
        if vert == (axis == 0):
            out += [x0, x1] if axis == 0 else [y0, y1]
    return out


def segment_boxes(section, ext_start=0.0, ext_end=0.0):
    """Axis-aligned rectangles (x0, y0, x1, y1) covering a polyline section.
    Internal corners are filled (each segment extends w/2 past an inner vertex);
    the two section ends can be extended by ext_start / ext_end."""
    pts, w = np.asarray(section.pts, float), section.width
    n = len(pts) - 1
    boxes = []
    for i in range(n):
        p0, p1 = pts[i].copy(), pts[i + 1].copy()
        d = p1 - p0
        L = np.hypot(*d)
        if L < 1e-9:
            continue
        u = d / L
        e0 = w / 2 if i > 0 else ext_start
        e1 = w / 2 if i < n - 1 else ext_end
        p0, p1 = p0 - u * e0, p1 + u * e1
        nrm = np.array([-u[1], u[0]]) * w / 2
        q = np.array([p0 + nrm, p0 - nrm, p1 + nrm, p1 - nrm])
        boxes.append((q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max()))
    return boxes


def is_manhattan(section):
    d = np.diff(np.asarray(section.pts, float), axis=0)
    return bool(np.all((np.abs(d[:, 0]) < 1e-9) | (np.abs(d[:, 1]) < 1e-9)))


def section_polygon(section, ext_start=0.0, ext_end=0.0):
    """Outline polygon (x, y) of a curved section (e.g. a ring arc): the centre-line
    offset by ±w/2 along the local normal, ends extended along the tangent."""
    p = np.asarray(section.pts, float).copy()
    w = section.width
    t0 = (p[1] - p[0]) / np.linalg.norm(p[1] - p[0])
    t1 = (p[-1] - p[-2]) / np.linalg.norm(p[-1] - p[-2])
    p[0] -= t0 * ext_start
    p[-1] += t1 * ext_end
    seg = np.diff(p, axis=0)
    seg /= np.linalg.norm(seg, axis=1)[:, None]
    tang = np.vstack([seg[:1], seg[:-1] + seg[1:], seg[-1:]])    # ends: end segment; else bisector
    tang /= np.linalg.norm(tang, axis=1)[:, None]
    nrm = np.c_[-tang[:, 1], tang[:, 0]]
    left, right = p + nrm * w / 2, p - nrm * w / 2
    outline = np.vstack([left, right[::-1]])
    return outline[:, 0], outline[:, 1]


def curved_runs(section, min_turn_deg=0.5):
    """Bounding boxes (x0, y0, x1, y1) of the bent stretches of a polyline section
    (consecutive vertices that turn by more than min_turn_deg), widened by w/2."""
    p = np.asarray(section.pts, float)
    if len(p) < 3:
        return []
    seg = np.diff(p, axis=0)
    ang = np.arctan2(seg[:, 1], seg[:, 0])
    turn = np.abs((np.diff(ang) + np.pi) % (2 * np.pi) - np.pi) > np.deg2rad(min_turn_deg)
    out, k, h = [], 0, section.width / 2
    while k < len(turn):
        if not turn[k]:
            k += 1
            continue
        j = k
        while j + 1 < len(turn) and turn[j + 1]:
            j += 1
        q = p[k:j + 3]                       # vertices of segments k .. j+1
        out.append((q[:, 0].min() - h, q[:, 1].min() - h, q[:, 0].max() + h, q[:, 1].max() + h))
        k = j + 1
    return out


class SRSubArrayModel(PatchModel):
    """Works with any layout object that offers sections / elements / patch_outline
    (SRSubArray = corporate T feed, RingSRSubArray = series ring feed)."""

    def __init__(self, sr=None, substrate=None, settings=None, sim_path=None,
                 board_margin=1.5, line_res=0.1, min_cell=0.02, port_len=1.5,
                 curve_res=0.05, mitre_bends=True, dump_fields=False):
        self.sr = sr or SRSubArray()
        if not getattr(self.sr, 'sections', None):
            self.sr.build()
        substrate = substrate or Substrate(eps_r=self.sr.eps_r, h=self.sr.h, name='RO4350B')
        settings = settings or SimSettings(f0=self.sr.f0, end_criteria=1e-4)
        super().__init__(CPPatch(L=self.sr.L, cut=self.sr.cut), substrate, settings,
                         sim_path or os.path.join(os.path.expanduser('~'), 'openEMS_sims',
                                                  'sr_subarray'))
        self.board_margin, self.line_res, self.min_cell, self.port_len = \
            board_margin, line_res, min_cell, port_len
        self.curve_res = curve_res
        self.mitre_bends = mitre_bends      # chamfer every 90° bend (Douville-James)
        self.dump_fields = dump_fields      # E / J planes at the ISM frequencies
        self.mitred = []
        self.curved = []
        self.curved_boxes = []

    # ---- geometry ------------------------------------------------------------------
    def _layout(self):
        """Metal boxes, patch polygons, board extent and port position."""
        sr = self.sr
        inp = next(s for s in sr.sections if s.name == 'input_50')
        x_in, y_in0 = inp.pts[0]
        # board = patch bounding box + margin (works for the 2x2 and the 4x4)
        pc = np.vstack([np.c_[sr.patch_outline(c, r)] for _, c, r, _ in sr.elements])
        edge = np.abs(pc).max() + self.board_margin
        self.board = (-edge, min(-edge, y_in0 - self.port_len - 0.5), edge, edge)  # x0 y0 x1 y1
        self.x_in, self.y_ref = x_in, y_in0
        node_ext = getattr(sr, 'node_ext', None) or \
            {'stemA': sr.w70 / 2, 'stemB': sr.w70 / 2, 'input_q35': sr.w50 / 2}
        boxes, self.curved, self.mitred, self.curved_boxes = [], [], [], []
        cuts = mitre.joint_chamfers(sr.sections, sr.h) if self.mitre_bends else {}
        for s in sr.sections:
            e1 = node_ext.get(s.name, 0.0)
            if is_manhattan(s):
                if self.mitre_bends and mitre.needs_polygon(s, cuts.get(s.name)):
                    self.mitred.append(mitre.manhattan_polygon(s, sr.h, 0.0, e1, cuts.get(s.name)))
                else:
                    boxes += segment_boxes(s, 0.0, e1)
            else:
                self.curved.append(section_polygon(s, 0.0, e1))
                self.curved_boxes += curved_runs(s)
        # 50 Ω input line extended from y_in0 down to the board edge (port section)
        w = sr.w50                  # (the port draws the first port_len itself)
        boxes.append((x_in - w / 2, self.board[1] + self.port_len, x_in + w / 2, y_in0))
        polys = [sr.patch_outline(c, r) for _, c, r, _ in sr.elements]
        return boxes, polys

    def build(self):
        from CSXCAD import ContinuousStructure
        from openEMS import openEMS

        s, c, sr = self.sub, self.cfg, self.sr
        boxes, polys = self._layout()
        bx0, by0, bx1, by1 = self.board

        self.fdtd = openEMS(NrTS=c.max_timesteps, EndCriteria=c.end_criteria)
        self.fdtd.SetGaussExcite(c.f0, c.fc)
        self.fdtd.SetBoundaryCond(['PML_%d' % c.pml_cells] * 6)
        self.csx = ContinuousStructure()
        self.fdtd.SetCSX(self.csx)
        self.mesh = self.csx.GetGrid()
        self.mesh.SetDeltaUnit(c.unit)

        sub = self.csx.AddMaterial(s.name, epsilon=s.eps_r, kappa=s.kappa(c.f0, EPS0))
        sub.AddBox([bx0, by0, 0], [bx1, by1, s.h], priority=0)
        if c.copper_loss:
            metal = self.csx.AddConductingSheet('copper', conductivity=c.cu_sigma, thickness=c.cu_t)
            gnd = self.csx.AddConductingSheet('gnd', conductivity=c.cu_sigma, thickness=c.cu_t)
        else:
            metal = self.csx.AddMetal('copper')
            gnd = self.csx.AddMetal('gnd')
        gnd.AddBox([bx0, by0, 0], [bx1, by1, 0], priority=10)
        for px, py in polys:
            metal.AddPolygon([px, py], norm_dir='z', elevation=s.h, priority=10)
        port_y1 = by0 + self.port_len
        for x0, y0, x1, y1 in boxes:
            metal.AddBox([x0, y0, s.h], [x1, y1, s.h], priority=10)
        for px, py in self.curved + self.mitred:
            metal.AddPolygon([px, py], norm_dir='z', elevation=s.h, priority=10)

        # ---- mesh: every metal edge, graded fill, slivers merged -----------------
        xb = [b[0] for b in boxes] + [b[2] for b in boxes]
        yb = [b[1] for b in boxes] + [b[3] for b in boxes]
        for px, py in self.mitred:          # mitred lines: their straight edges
            xb += list(px)
            yb += list(py)
        cb = np.array(self.curved_boxes).reshape(-1, 4)
        for px, py in self.curved:          # curved lines: outline vertices off the bends ...
            off = ~np.any((px[:, None] > cb[:, 0] + 1e-6) & (px[:, None] < cb[:, 2] - 1e-6) &
                          (py[:, None] > cb[:, 1] + 1e-6) & (py[:, None] < cb[:, 3] - 1e-6), axis=1)
            xb += list(px[off])
            yb += list(py[off])
        for x0, y0, x1, y1 in self.curved_boxes:     # ... and fine cells over the bends only
            xb += list(np.arange(x0, x1 + 1e-9, self.curve_res))
            yb += list(np.arange(y0, y1 + 1e-9, self.curve_res))
        for px, py in polys:
            xb += list(px)
            yb += list(py)
        xb += [bx0, bx1, self.x_in]
        yb += [by0, by1, self.y_ref]
        kx, ky = strip_edges(boxes, 0), strip_edges(boxes, 1)
        xs = merge_lines(graded_lines(merge_lines(xb, self.min_cell, kx), self.line_res),
                         self.min_cell, kx)
        ys = merge_lines(graded_lines(merge_lines(yb, self.min_cell, ky), self.line_res),
                         self.min_cell, ky)
        # uniform lines along the port (MSL port needs >= 5 lines in its direction)
        port_ys = np.linspace(by0, port_y1, 13)
        ys = merge_lines(np.concatenate([ys[(ys < by0 - 1e-6) | (ys > port_y1 + 1e-6)], port_ys]),
                         self.min_cell, ky)
        pad = c.margin + c.pml_cells * c.air_res
        self.mesh.AddLine('x', np.concatenate([xs, [bx0 - pad, bx1 + pad]]))
        self.mesh.AddLine('y', np.concatenate([ys, [by0 - pad, by1 + pad]]))
        self.mesh.AddLine('z', np.linspace(0, s.h, c.sub_cells_z + 1))
        self.mesh.AddLine('z', [-pad, s.h + pad])
        self.mesh.SmoothMeshLines('x', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('y', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('z', c.air_res, c.growth)

        # ---- input port at the board edge, wave travelling +y, matched (Feed_R) ---
        w = sr.w50
        self.port = self.fdtd.AddMSLPort(
            1, metal, [self.x_in - w / 2, by0, s.h], [self.x_in + w / 2, port_y1, 0], 'y', 'z',
            excite=1, Feed_R=50, FeedShift=self.port_len / 6, MeasPlaneShift=self.port_len / 2,
            priority=10)

        # ---- NF2FF box in the air, half-way between board and PML -------------------
        g = c.margin / 2
        # Frequency-domain dumps on the AR grid of axial_ratio() (f0 ± 0.75 GHz, 61 points,
        # f0 included): the time-domain box dumps reached >8 GB on the 4x4 (20 M cells)
        # and filled the disk (2026-12-04). CalcNF2FF must then ask for these frequencies.
        self.nf2ff_freqs = np.linspace(c.f0 - 0.75e9, c.f0 + 0.75e9, 61)
        self.nf2ff = self.fdtd.CreateNF2FFBox(start=[bx0 - g, by0 - g, -g],
                                             stop=[bx1 + g, by1 + g, s.h + g],
                                             frequency=self.nf2ff_freqs)

        # ---- optional frequency-domain field planes (coupling / current plots) ----
        if self.dump_fields:
            fd = [24.0e9, c.f0, 24.25e9]
            for name, typ, z in (('E_sub', 10, s.h / 2),        # E inside the substrate
                                 ('E_air', 10, s.h + 0.05),      # fringing E just above
                                 ('J_cu', 13, s.h)):            # surface current on copper
                dmp = self.csx.AddDump(name, dump_type=typ, file_type=1, frequency=fd)
                dmp.AddBox([bx0, by0, z], [bx1, by1, z])

        n = [len(self.mesh.GetLines(d)) for d in 'xyz']
        print('Mesh: %d x %d x %d = %.2f M cells' % (*n, np.prod(n) / 1e6))
        os.makedirs(self.sim_path, exist_ok=True)
        self.csx.Write2XML(os.path.join(self.sim_path, 'model.xml'))
        return self

    # ---- results ---------------------------------------------------------------------
    def s11(self, span=1.5e9, n=1201, z_ref=50.0):
        """S11 / Zin at the start of the sub-array input line (y = y_ref)."""
        f = np.linspace(self.cfg.f0 - span, self.cfg.f0 + span, n)
        self.port.CalcPort(self.sim_path, f, ref_impedance=z_ref,
                           ref_plane_shift=self.y_ref - self.board[1])
        return S11Result(f, self.port.uf_ref / self.port.uf_inc, z0=z_ref,
                         p_inc=self.port.P_inc, p_acc=self.port.P_acc)

    def parameters(self):
        d = super().parameters()
        sr = self.sr
        d['subarray'] = {'type': type(sr).__name__, 'd_mm': sr.d, 'z_t': sr.z_t, 'lt': sr.lt,
                         'hand': sr.hand,
                         'sections': [{'name': x.name, 'Z_ohm': round(float(x.z), 2),
                                       'w_mm': round(float(x.width), 4),
                                       'len_mm': round(float(x.length), 4)} for x in sr.sections]}
        d['board_mm'] = [round(float(v), 3) for v in self.board]
        return d

    def plot_geometry(self, out_path=None):
        boxes, polys = self._layout()
        fig, ax = plt.subplots(figsize=(8, 8.5), num='SR geometry & mesh', clear=True)
        if self.mesh is not None:
            for x in self.mesh.GetLines('x'):
                ax.axvline(x, color='0.85', lw=0.3, zorder=0)
            for y in self.mesh.GetLines('y'):
                ax.axhline(y, color='0.85', lw=0.3, zorder=0)
        bx0, by0, bx1, by1 = self.board
        ax.add_patch(plt.Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fc='#e8f0e0', ec='g',
                                   lw=0.8, zorder=1, label='RO4350B board'))
        for px, py in polys:
            ax.fill(px, py, color='#c8a24a', ec='k', lw=0.5, zorder=2)
        for x0, y0, x1, y1 in boxes:
            ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, color='#9c7a1c', zorder=3))
        for px, py in self.curved + self.mitred:
            ax.fill(px, py, color='#9c7a1c', zorder=3)
        ax.add_patch(plt.Rectangle((self.x_in - self.sr.w50 / 2, by0), self.sr.w50, self.port_len,
                                   color='#9c7a1c', zorder=3))
        ax.add_patch(plt.Rectangle((self.x_in - 0.4, by0), 0.8, self.port_len, fill=False,
                                   ec='C3', lw=1.2, zorder=4, label='MSL port (50 Ω, matched)'))
        ax.axhline(self.y_ref, color='C3', ls=':', lw=1, label='S11 reference plane')
        ax.set_xlim(bx0 - 0.5, bx1 + 0.5)
        ax.set_ylim(by0 - 0.5, by1 + 0.5)
        ax.set_aspect('equal')
        ax.set_xlabel('x (mm)')
        ax.set_ylabel('y (mm)')
        kind = '4×4 array' if len(self.sr.elements) > 4 else '2×2 SR sub-array'
        ax.set_title('%s (%s), d = %.2f mm: geometry and xy mesh'
                     % (kind, 'ring feed' if self.curved else 'corporate T feed', self.sr.d),
                     fontsize=10)
        ax.legend(loc='upper left', fontsize=8)
        if out_path:
            fig.savefig(out_path, dpi=150)
        return fig
