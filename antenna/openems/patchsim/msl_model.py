# -*- coding: utf-8 -*-
"""Edge-fed CP patch: the same corner-truncated patch, fed by a real microstrip
line (optionally through a quarter-wave transformer) instead of an ideal probe.

    model = EdgeFedPatchModel(CPPatch(L=3.124, cut=0.30), feed=MicrostripFeed())
    model.build(); model.run()
    s11 = model.s11()                 # reference plane: transformer input
                                      # (or the patch edge if there is no transformer)
    ar  = model.axial_ratio(s11); pat = model.pattern(s11)

The feed line runs along +x from the patch edge to the +x side of the box and
continues *through* the PML, so the line is terminated without reflections.
The MSL port sits at the board edge and its reference plane is shifted back
(de-embedded) along the 50 Ω line.
"""
import os

import numpy as np
import matplotlib.pyplot as plt

from .geometry import graded_lines
from .feed import MicrostripFeed
from .model import PatchModel, EPS0
from .results import S11Result


class EdgeFedPatchModel(PatchModel):

    def __init__(self, patch=None, substrate=None, settings=None, sim_path=None,
                 feed=None):
        super().__init__(patch, substrate, settings, sim_path)
        self.feed = feed or MicrostripFeed()

    # geometry helpers --------------------------------------------------------------
    @property
    def x_edge(self):                        # patch edge where the feed enters
        return self.patch.L / 2

    @property
    def x_ref(self):                         # reference plane for S11 / Zin
        return self.x_edge + (self.feed.len_t or 0.0)

    @property
    def x_port(self):                        # MSL port start (board edge)
        return self.sub.size / 2

    def _strips(self):
        """(x0, x1, width) of each metal strip of the feed, patch side first."""
        f, w = self.feed, self.feed.widths
        strips = []
        x = self.x_edge
        if f.z_t is not None:
            strips.append((x, x + f.len_t, w['transformer']))
            x += f.len_t
        strips.append((x, None, w['line']))   # None → to the end of the box
        return strips

    # ------------------------------------------------------------------------------
    def build(self):
        from CSXCAD import ContinuousStructure
        from openEMS import openEMS

        p, s, c, fd = self.patch, self.sub, self.cfg, self.feed
        fd.resolve(s.h, s.eps_r, c.f0)
        if self.x_ref + fd.port_len + 0.5 > self.x_port:
            raise ValueError('Feed does not fit on the board: increase Substrate.size')

        self.fdtd = openEMS(NrTS=c.max_timesteps, EndCriteria=c.end_criteria)
        self.fdtd.SetGaussExcite(c.f0, c.fc)
        self.fdtd.SetBoundaryCond(['PML_%d' % c.pml_cells] * 6)
        self.csx = ContinuousStructure()
        self.fdtd.SetCSX(self.csx)
        self.mesh = self.csx.GetGrid()
        self.mesh.SetDeltaUnit(c.unit)

        a, hs = p.L / 2, s.size / 2
        pad = c.margin + c.pml_cells * c.air_res
        box_xy, z_top, z_bot = hs + pad, s.h + pad, -pad
        x_end = box_xy                       # line/substrate run into the +x PML

        sub = self.csx.AddMaterial(s.name, epsilon=s.eps_r, kappa=s.kappa(c.f0, EPS0))
        sub.AddBox([-hs, -hs, 0], [x_end, hs, s.h], priority=0)
        if c.copper_loss:
            metal = self.csx.AddConductingSheet('copper', conductivity=c.cu_sigma, thickness=c.cu_t)
            gnd = self.csx.AddConductingSheet('gnd', conductivity=c.cu_sigma, thickness=c.cu_t)
        else:
            metal = self.csx.AddMetal('copper')
            gnd = self.csx.AddMetal('gnd')
        gnd.AddBox([-hs, -hs, 0], [x_end, hs, 0], priority=10)

        px, py = p.outline()
        metal.AddPolygon([px, py], norm_dir='z', elevation=s.h, priority=10)

        strips = self._strips()
        for x0, x1, w in strips[:-1]:        # transformer (port draws the 50 Ω line)
            metal.AddBox([x0, -w / 2, s.h], [x1, w / 2, s.h], priority=10)
        x0_line, _, w_line = strips[-1]
        # 50 Ω line from transformer/patch to the port, and from the port into the PML
        metal.AddBox([x0_line, -w_line / 2, s.h], [self.x_port - fd.port_len, w_line / 2, s.h],
                     priority=10)
        metal.AddBox([self.x_port, -w_line / 2, s.h], [x_end, w_line / 2, s.h], priority=10)

        # ---- mesh ---------------------------------------------------------------
        w_min = min(fd.widths.values())
        fine = min(c.patch_res, w_min / 3)
        y_bp = [-a, 0, a]
        for _, _, w in strips:
            y_bp += [-w / 2, w / 2]
        ys = graded_lines(y_bp, fine)
        y_extra = [-a - c.patch_res, a + c.patch_res]
        x_bp = [-a, 0, a, self.x_ref]
        xs = graded_lines(x_bp, c.patch_res)
        # uniform cells along the port section (>= 5 lines needed by the MSL port)
        port_x = np.linspace(self.x_port - fd.port_len, self.x_port, 13)
        self.mesh.AddLine('x', np.concatenate([xs, [-a - c.patch_res], port_x,
                                               [-hs, -box_xy, box_xy]]))
        self.mesh.AddLine('y', np.concatenate([ys, y_extra, [-hs, hs, -box_xy, box_xy]]))
        self.mesh.AddLine('z', np.linspace(0, s.h, c.sub_cells_z + 1))
        self.mesh.AddLine('z', [z_bot, z_top])
        self.mesh.SmoothMeshLines('x', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('y', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('z', c.air_res, c.growth)

        # ---- MSL port: start at the board edge, pointing toward the patch ----------
        self.port = self.fdtd.AddMSLPort(
            1, metal, [self.x_port, -w_line / 2, s.h],
            [self.x_port - fd.port_len, w_line / 2, 0], 'x', 'z', excite=-1,
            FeedShift=fd.port_len / 6, MeasPlaneShift=fd.port_len / 2, priority=10)

        self.nf2ff = self.fdtd.CreateNF2FFBox()

        n = [len(self.mesh.GetLines(d)) for d in 'xyz']
        print('Mesh: %d x %d x %d = %.2f M cells' % (*n, np.prod(n) / 1e6))
        print('Feed:', fd.as_dict())
        os.makedirs(self.sim_path, exist_ok=True)
        self.csx.Write2XML(os.path.join(self.sim_path, 'model.xml'))
        return self

    # ------------------------------------------------------------------------------
    def s11(self, span=1.5e9, n=1201, z_ref=None):
        """S11 / Zin at the reference plane ``x_ref`` (transformer input, or the
        patch edge when there is no transformer), de-embedded along the line."""
        f = np.linspace(self.cfg.f0 - span, self.cfg.f0 + span, n)
        z_ref = z_ref or self.feed.z_line
        self.port.CalcPort(self.sim_path, f, ref_impedance=z_ref,
                           ref_plane_shift=self.x_port - self.x_ref)
        return S11Result(f, self.port.uf_ref / self.port.uf_inc, z0=z_ref,
                         p_inc=self.port.P_inc, p_acc=self.port.P_acc)

    def parameters(self):
        d = super().parameters()
        d['feed'] = self.feed.as_dict()
        return d

    def plot_geometry(self, out_path=None):
        fig = super().plot_geometry(None)
        ax = fig.axes[0]
        for x0, x1, w in self._strips():
            x1 = self.x_port + 1 if x1 is None else x1
            ax.add_patch(plt.Rectangle((x0, -w / 2), x1 - x0, w, color='#c8a24a', alpha=0.8))
        ax.axvline(self.x_ref, color='C3', ls=':', lw=1, label='S11 reference plane')
        ax.set_xlim(-0.8 * self.patch.L, self.x_port + 0.5)
        ax.set_ylim(-0.8 * self.patch.L, 0.8 * self.patch.L)
        ax.set_title('Edge-fed CP patch: L = %.3f, cut = %.2f, %s'
                     % (self.patch.L, self.patch.cut,
                        'no transformer' if self.feed.z_t is None else
                        'λ/4: %.0f Ω × %.2f mm' % (self.feed.z_t, self.feed.len_t)), fontsize=9)
        ax.legend(loc='upper left', fontsize=8)
        if out_path:
            fig.savefig(out_path, dpi=150)
        return fig
