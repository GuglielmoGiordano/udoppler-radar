# -*- coding: utf-8 -*-
"""Feed network alone, as a 5-port: the ring 2x2 feed with the patches and their
94 Ω transformers removed and a matched 50 Ω MSL port at each transformer end.

This measures what the full sub-array run can only infer from the fields: the
power split and the phase of each tap, plus the match of the network itself.
Same board, same lines, same mesh rules as ``SRSubArrayModel``.

    sr = RingSRSubArray(L=3.098, z_in=50).build()
    m = FeedPortsModel(sr).build(); m.run()
    res = m.split()                 # |S_k1|, arg S_k1 at the transformer ends

Port 1 = input (board edge, wave along +y). Ports 2..5 = BL, TL, TR, BR in ring
order: each starts ``port_len`` beyond the transformer end (towards where the
patch was) and its reference plane is moved back to the transformer end.
"""
import os

import numpy as np
import matplotlib.pyplot as plt

from .model import EPS0
from .sr_model import SRSubArrayModel, merge_lines, strip_edges
from .geometry import graded_lines
from .ring_subarray import RING_ORDER


class _FeedOnly:
    """View of a layout without the patch transformers (the board size still
    comes from the patch outlines, so it matches the full model)."""

    def __init__(self, sr):
        self._sr = sr
        self.sections = [s for s in sr.sections if not s.name.endswith('_xfmr')]

    def __getattr__(self, k):
        return getattr(self._sr, k)


class FeedPortsModel(SRSubArrayModel):

    def __init__(self, sr, **kw):
        kw.setdefault('min_cell', 0.03)
        super().__init__(_FeedOnly(sr), **kw)
        self.layout = sr
        self.out_ports = []

    def _layout(self):
        boxes, _ = super()._layout()       # board still sized by the patch outlines
        return boxes, []                   # ... but no patches

    def _out_port_boxes(self):
        """(name, start, stop, prop_dir, centre, axis) of the four output ports."""
        out, w, lp = [], self.layout.w50, self.port_len
        for n in RING_ORDER:
            fp, te = self.layout.feed_points(n)
            v = (fp - te) / np.linalg.norm(fp - te)       # towards where the patch was
            ax = 0 if abs(v[0]) > 0.5 else 1
            outer = te + v * lp
            a0, a1 = outer.copy(), te.copy()               # start = outer end, stop = te
            a0[1 - ax] -= w / 2
            a1[1 - ax] += w / 2
            out.append((n, a0, a1, 'xy'[ax], te, ax))
        return out

    def build(self):
        from CSXCAD import ContinuousStructure
        from openEMS import openEMS

        s, c = self.sub, self.cfg
        boxes, _ = self._layout()                          # patches dropped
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
        for x0, y0, x1, y1 in boxes:
            metal.AddBox([x0, y0, s.h], [x1, y1, s.h], priority=10)
        for px, py in self.curved + self.mitred:
            metal.AddPolygon([px, py], norm_dir='z', elevation=s.h, priority=10)

        # ---- mesh (same rules as SRSubArrayModel) + uniform lines along every port --
        xb = [b[0] for b in boxes] + [b[2] for b in boxes]
        yb = [b[1] for b in boxes] + [b[3] for b in boxes]
        for px, py in self.mitred:
            xb += list(px)
            yb += list(py)
        cb = np.array(self.curved_boxes).reshape(-1, 4)
        for px, py in self.curved:
            off = ~np.any((px[:, None] > cb[:, 0] + 1e-6) & (px[:, None] < cb[:, 2] - 1e-6) &
                          (py[:, None] > cb[:, 1] + 1e-6) & (py[:, None] < cb[:, 3] - 1e-6), axis=1)
            xb += list(px[off])
            yb += list(py[off])
        for x0, y0, x1, y1 in self.curved_boxes:
            xb += list(np.arange(x0, x1 + 1e-9, self.curve_res))
            yb += list(np.arange(y0, y1 + 1e-9, self.curve_res))
        ports = self._out_port_boxes()
        for _, a0, a1, _, _, ax in ports:                  # strip edges across each port
            (yb if ax == 0 else xb).extend([a0[1 - ax], a1[1 - ax]])
        xb += [bx0, bx1, self.x_in]
        yb += [by0, by1, self.y_ref]
        keep = [strip_edges(boxes, 0), strip_edges(boxes, 1)]
        for _, a0, a1, _, _, ax in ports:
            keep[1 - ax] += [a0[1 - ax], a1[1 - ax]]
        lines = [merge_lines(graded_lines(merge_lines(v, self.min_cell, k), self.line_res),
                             self.min_cell, k) for v, k in zip((xb, yb), keep)]
        port_y1 = by0 + self.port_len
        runs = [(1, by0, port_y1)] + [(ax, min(a0[ax], a1[ax]), max(a0[ax], a1[ax]))
                                      for _, a0, a1, _, _, ax in ports]
        for ax, lo, hi in runs:                            # 13 uniform lines along each port
            v = lines[ax]
            lines[ax] = merge_lines(np.concatenate([v[(v < lo - 1e-6) | (v > hi + 1e-6)],
                                                    np.linspace(lo, hi, 13)]), self.min_cell,
                                    keep[ax])   # strip edges win over the uniform port lines
        pad = c.margin + c.pml_cells * c.air_res
        self.mesh.AddLine('x', np.concatenate([lines[0], [bx0 - pad, bx1 + pad]]))
        self.mesh.AddLine('y', np.concatenate([lines[1], [by0 - pad, by1 + pad]]))
        self.mesh.AddLine('z', np.linspace(0, s.h, c.sub_cells_z + 1))
        self.mesh.AddLine('z', [-pad, s.h + pad])
        self.mesh.SmoothMeshLines('x', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('y', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('z', c.air_res, c.growth)

        # ---- ports: 1 = input (excited), 2..5 = BL TL TR BR (matched, passive) -----
        w = self.layout.w50
        self.port = self.fdtd.AddMSLPort(
            1, metal, [self.x_in - w / 2, by0, s.h], [self.x_in + w / 2, port_y1, 0], 'y', 'z',
            excite=1, Feed_R=50, FeedShift=self.port_len / 6, MeasPlaneShift=self.port_len / 2,
            priority=10)
        self.out_ports = []
        for k, (n, a0, a1, pdir, te, ax) in enumerate(ports):
            p = self.fdtd.AddMSLPort(k + 2, metal, [a0[0], a0[1], s.h], [a1[0], a1[1], 0], pdir,
                                     'z', excite=0, Feed_R=50,
                                     MeasPlaneShift=self.port_len / 2, priority=10)
            self.out_ports.append((n, p))

        n = [len(self.mesh.GetLines(d)) for d in 'xyz']
        print('Mesh: %d x %d x %d = %.2f M cells' % (*n, np.prod(n) / 1e6))
        os.makedirs(self.sim_path, exist_ok=True)
        self.csx.Write2XML(os.path.join(self.sim_path, 'model.xml'))
        return self

    # ---- results ---------------------------------------------------------------------
    def split(self, span=1.0e9, n=401, z_ref=50.0):
        """S11 at the input reference plane and S_k1 at the four transformer ends."""
        f = np.linspace(self.cfg.f0 - span, self.cfg.f0 + span, n)
        self.port.CalcPort(self.sim_path, f, ref_impedance=z_ref,
                           ref_plane_shift=self.y_ref - self.board[1])
        inc = self.port.uf_inc
        out = {'f': f, 'S11': self.port.uf_ref / inc}
        for name, p in self.out_ports:
            p.CalcPort(self.sim_path, f, ref_impedance=z_ref, ref_plane_shift=self.port_len)
            out[name] = p.uf_ref / inc
        return out

    def plot_geometry(self, out_path=None):
        fig = super().plot_geometry()
        ax = fig.axes[0]
        for n, a0, a1, _, _, _ in self._out_port_boxes():
            x0, y0 = np.minimum(a0, a1)
            x1, y1 = np.maximum(a0, a1)
            ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, color='#9c7a1c', zorder=3))
            ax.add_patch(plt.Rectangle((x0 - 0.1, y0 - 0.1), x1 - x0 + 0.2, y1 - y0 + 0.2,
                                       fill=False, ec='C3', lw=1.2, zorder=4))
            ax.text((x0 + x1) / 2, (y0 + y1) / 2 + 0.5, n, color='C3', ha='center', fontsize=8)
        ax.set_title('Ring feed alone, 5 ports (patches removed)', fontsize=10)
        if out_path:
            fig.savefig(out_path, dpi=150)
        return fig


class _PatchesOnly:
    """View of a layout with only the patches and their 94 Ω transformers."""

    def __init__(self, sr):
        self._sr = sr
        self.sections = [s for s in sr.sections if s.name.endswith('_xfmr')]

    def __getattr__(self, k):
        return getattr(self._sr, k)


class PatchPortsModel(SRSubArrayModel):
    """The four patches + 94 Ω transformers alone, a matched 50 Ω MSL port on each
    transformer end (ports 2..5 = BL, TL, TR, BR, i.e. ring order), feed removed.
    The board is square and centred, so the layout is invariant under a 90°
    rotation (BL → TL → TR → BR) and S is circulant: one excited port gives it all.

        m = PatchPortsModel(RingSRSubArray(L=3.108).build(), excite='BL').build()
        m.run(); S = m.s_column()          # {name: S_k,exc} at the transformer ends
    """

    def __init__(self, sr, excite='BL', **kw):
        kw.setdefault('min_cell', 0.03)
        super().__init__(_PatchesOnly(sr), **kw)
        self.layout, self.excite = sr, excite
        self.ports = []

    def _layout(self):
        sr = self.sr
        pc = np.vstack([np.c_[sr.patch_outline(c, r)] for _, c, r, _ in sr.elements])
        edge = np.abs(pc).max() + self.board_margin
        self.board = (-edge, -edge, edge, edge)
        boxes, self.curved, self.mitred, self.curved_boxes = [], [], [], []
        from .sr_model import segment_boxes
        for s in sr.sections:                              # transformers: straight boxes
            boxes += segment_boxes(s, 0.0, 0.0)
        polys = [sr.patch_outline(c, r) for _, c, r, _ in sr.elements]
        return boxes, polys

    def _port_boxes(self):
        out, w, lp = [], self.layout.w50, self.port_len
        for n in RING_ORDER:
            fp, te = self.layout.feed_points(n)
            v = (fp - te) / np.linalg.norm(fp - te)       # towards the patch
            ax = 0 if abs(v[0]) > 0.5 else 1
            a0, a1 = (te - v * lp).copy(), te.copy()       # start = outer end, stop = te
            a0[1 - ax] -= w / 2
            a1[1 - ax] += w / 2
            out.append((n, a0, a1, 'xy'[ax], ax))
        return out

    def build(self):
        from CSXCAD import ContinuousStructure
        from openEMS import openEMS

        s, c = self.sub, self.cfg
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
        for x0, y0, x1, y1 in boxes:
            metal.AddBox([x0, y0, s.h], [x1, y1, s.h], priority=10)

        xb = [b[0] for b in boxes] + [b[2] for b in boxes] + [bx0, bx1]
        yb = [b[1] for b in boxes] + [b[3] for b in boxes] + [by0, by1]
        for px, py in polys:
            xb += list(px)
            yb += list(py)
        ports = self._port_boxes()
        for _, a0, a1, _, ax in ports:
            (yb if ax == 0 else xb).extend([a0[1 - ax], a1[1 - ax]])
        keep = [strip_edges(boxes, 0), strip_edges(boxes, 1)]
        for _, a0, a1, _, ax in ports:
            keep[1 - ax] += [a0[1 - ax], a1[1 - ax]]
        lines = [merge_lines(graded_lines(merge_lines(v, self.min_cell, k), self.line_res),
                             self.min_cell, k) for v, k in zip((xb, yb), keep)]
        for _, a0, a1, _, ax in ports:                     # 13 uniform lines along each port
            lo, hi = min(a0[ax], a1[ax]), max(a0[ax], a1[ax])
            v = lines[ax]
            lines[ax] = merge_lines(np.concatenate([v[(v < lo - 1e-6) | (v > hi + 1e-6)],
                                                    np.linspace(lo, hi, 13)]), self.min_cell,
                                    keep[ax])   # strip edges win over the uniform port lines
        pad = c.margin + c.pml_cells * c.air_res
        self.mesh.AddLine('x', np.concatenate([lines[0], [bx0 - pad, bx1 + pad]]))
        self.mesh.AddLine('y', np.concatenate([lines[1], [by0 - pad, by1 + pad]]))
        self.mesh.AddLine('z', np.linspace(0, s.h, c.sub_cells_z + 1))
        self.mesh.AddLine('z', [-pad, s.h + pad])
        self.mesh.SmoothMeshLines('x', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('y', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('z', c.air_res, c.growth)

        self.ports = []
        for k, (n, a0, a1, pdir, _) in enumerate(ports):
            exc = 1 if n == self.excite else 0
            p = self.fdtd.AddMSLPort(k + 2, metal, [a0[0], a0[1], s.h], [a1[0], a1[1], 0], pdir,
                                     'z', excite=exc, Feed_R=50,
                                     FeedShift=self.port_len / 6 if exc else 0,
                                     MeasPlaneShift=self.port_len / 2, priority=10)
            self.ports.append((n, p))
        n = [len(self.mesh.GetLines(d)) for d in 'xyz']
        print('Mesh: %d x %d x %d = %.2f M cells' % (*n, np.prod(n) / 1e6))
        os.makedirs(self.sim_path, exist_ok=True)
        self.csx.Write2XML(os.path.join(self.sim_path, 'model.xml'))
        return self

    def s_column(self, span=1.0e9, n=401, z_ref=50.0):
        """{'f': f, name: S_(name, excited)} with reference planes at the transformer ends."""
        f = np.linspace(self.cfg.f0 - span, self.cfg.f0 + span, n)
        for _, p in self.ports:
            p.CalcPort(self.sim_path, f, ref_impedance=z_ref, ref_plane_shift=self.port_len)
        inc = dict(self.ports)[self.excite].uf_inc
        out = {'f': f}
        for name, p in self.ports:
            out[name] = p.uf_ref / inc
        return out

    def plot_geometry(self, out_path=None):
        boxes, polys = self._layout()
        fig, ax = plt.subplots(figsize=(7.5, 7.5), num='Patch ports', clear=True)
        bx0, by0, bx1, by1 = self.board
        ax.add_patch(plt.Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fc='#e8f0e0', ec='g'))
        for px, py in polys:
            ax.fill(px, py, color='#c8a24a', ec='k', lw=0.5)
        for x0, y0, x1, y1 in boxes:
            ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, color='#9c7a1c'))
        for k, (n, a0, a1, _, _) in enumerate(self._port_boxes()):
            x0, y0 = np.minimum(a0, a1)
            x1, y1 = np.maximum(a0, a1)
            ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, color='#9c7a1c'))
            ax.add_patch(plt.Rectangle((x0 - .1, y0 - .1), x1 - x0 + .2, y1 - y0 + .2, fill=False,
                                       ec='C3' if n == self.excite else 'C0', lw=1.2))
            ax.text((x0 + x1) / 2, (y0 + y1) / 2 + 0.45, 'P%d %s' % (k + 2, n), ha='center',
                    fontsize=8, color='C3' if n == self.excite else 'C0')
        if self.mesh is not None:
            for x in self.mesh.GetLines('x'):
                ax.axvline(x, color='k', lw=0.2, alpha=0.3)
            for y in self.mesh.GetLines('y'):
                ax.axhline(y, color='k', lw=0.2, alpha=0.3)
        ax.set_xlim(bx0 - .3, bx1 + .3)
        ax.set_ylim(by0 - .3, by1 + .3)
        ax.set_aspect('equal')
        ax.set_title('Patches alone, ports 2..5 at the transformer ends (red = excited)',
                     fontsize=10)
        if out_path:
            fig.savefig(out_path, dpi=150)
        return fig
