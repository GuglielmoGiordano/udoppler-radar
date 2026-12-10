# -*- coding: utf-8 -*-
"""Reactive microstrip T-junction with a quarter-wave transformer on the stem.

The building block of the corporate feed (15 of them in the 4x4 array):

                 port 3  <──────────┬──────────>  port 2       50 Ω outputs (±x)
                                    │  stem: Z_s, len_s  (35.4 Ω λ/4 → 50 Ω in)
                                    │
                                    │  50 Ω
                                  port 1 (input, from -y)

Two matched 50 Ω outputs in parallel give 25 Ω at the junction; the stem
transformer brings it back to 50 Ω: Z_s = sqrt(25·50) = 35.4 Ω.

Three MSL ports, port 1 excited. Reference planes (de-embedded):
  port 1 → bottom end of the stem transformer   (S11 = what the feed line sees)
  port 2/3 → x = ±x_ref                           (phase reference for path lengths)
Every line runs through the PML, so there are no end reflections.
"""
import os
from dataclasses import dataclass

import numpy as np
import matplotlib.pyplot as plt

from .feed import msl_width, msl_quarter_wave
from .geometry import Substrate, graded_lines
from .model import SimSettings, EPS0
from .results import band_edges, shade_band, ISM_BAND


@dataclass
class TJunction:
    z_line: float = 50.0
    z_s: float = 35.36            # stem transformer impedance
    len_s: float = None           # stem transformer length (None → λg/4)
    arm: float = 4.0              # mm, length of each line from junction to port start
    port_len: float = 1.5
    x_ref: float = 1.0            # mm, output reference planes at x = ±x_ref

    def resolve(self, h, eps_r, f0):
        self.w = msl_width(self.z_line, h, eps_r)
        self.w_s = msl_width(self.z_s, h, eps_r)
        if self.len_s is None:
            self.len_s = msl_quarter_wave(self.w_s, h, eps_r, f0)
        return self


class TJunctionModel:
    def __init__(self, tee=None, substrate=None, settings=None, sim_path=None):
        self.tee = tee or TJunction()
        self.sub = substrate or Substrate()
        self.cfg = settings or SimSettings(end_criteria=1e-5, patch_res=0.04)
        self.sim_path = sim_path or os.path.join(os.path.expanduser('~'), 'openEMS_sims', 'tjunction')
        self.ports = []

    def build(self):
        from CSXCAD import ContinuousStructure
        from openEMS import openEMS

        t, s, c = self.tee, self.sub, self.cfg
        t.resolve(s.h, s.eps_r, c.f0)
        w, ws, ls = t.w, t.w_s, t.len_s
        y_j = -w / 2                       # bottom edge of the horizontal line
        y_s = y_j - ls                     # bottom end of the stem transformer
        X = w / 2 + t.arm + t.port_len     # port starts at ±X
        Y = y_s - t.arm - t.port_len       # input port start
        pad = 2.0 + c.pml_cells * c.air_res
        bx0, bx1, by0, by1 = -X - pad, X + pad, Y - pad, w / 2 + 3.0 + c.pml_cells * c.air_res
        z_top, z_bot = s.h + 3.0 + c.pml_cells * c.air_res, -(1.0 + c.pml_cells * c.air_res)

        fdtd = openEMS(NrTS=c.max_timesteps, EndCriteria=c.end_criteria)
        fdtd.SetGaussExcite(c.f0, c.fc)
        fdtd.SetBoundaryCond(['PML_%d' % c.pml_cells] * 6)
        csx = ContinuousStructure()
        fdtd.SetCSX(csx)
        mesh = csx.GetGrid()
        mesh.SetDeltaUnit(c.unit)

        sub = csx.AddMaterial(s.name, epsilon=s.eps_r, kappa=s.kappa(c.f0, EPS0))
        sub.AddBox([bx0, by0, 0], [bx1, by1, s.h], priority=0)
        gnd = csx.AddMetal('gnd')
        gnd.AddBox([bx0, by0, 0], [bx1, by1, 0], priority=10)
        cu = csx.AddMetal('copper')
        # horizontal 50 Ω line between the two output ports, and into the PML
        cu.AddBox([-X + t.port_len, -w / 2, s.h], [X - t.port_len, w / 2, s.h], priority=10)
        cu.AddBox([X, -w / 2, s.h], [bx1, w / 2, s.h], priority=10)
        cu.AddBox([bx0, -w / 2, s.h], [-X, w / 2, s.h], priority=10)
        # stem: transformer + 50 Ω feed line, and into the PML
        cu.AddBox([-ws / 2, y_s, s.h], [ws / 2, y_j, s.h], priority=10)
        cu.AddBox([-w / 2, Y + t.port_len, s.h], [w / 2, y_s, s.h], priority=10)
        cu.AddBox([-w / 2, by0, s.h], [w / 2, Y, s.h], priority=10)

        fine = min(c.patch_res, w / 4, ws / 4)
        # fine cells across line widths and around the junction, coarser along the lines
        xj = max(ws, w) / 2 + 0.3
        xs = graded_lines([-xj, -w / 2, -ws / 2, 0, ws / 2, w / 2, xj], fine)
        ys = np.concatenate([graded_lines([y_j - 0.3, y_j, 0, w / 2], fine),
                             graded_lines([Y + t.port_len, y_s, y_j - 0.3], 0.1)])
        # round + unique: the port linspace and the graded lines share end points that
        # differ by ~1e-15 mm, which otherwise leaves a zero-width cell (dt -> 1e-16 s)
        uniq = lambda a: np.unique(np.round(np.asarray(a, dtype=float), 6))
        mesh.AddLine('x', uniq(np.concatenate([xs, np.linspace(X - t.port_len, X, 9),
                                               np.linspace(-X, -X + t.port_len, 9), [bx0, bx1]])))
        mesh.AddLine('y', uniq(np.concatenate([ys, np.linspace(Y, Y + t.port_len, 9), [by0, by1]])))
        mesh.AddLine('z', np.linspace(0, s.h, c.sub_cells_z + 1))
        mesh.AddLine('z', [z_bot, z_top])
        mesh.SmoothMeshLines('x', c.sub_res(s.eps_r), c.growth)
        mesh.SmoothMeshLines('y', c.sub_res(s.eps_r), c.growth)
        mesh.SmoothMeshLines('z', c.air_res, c.growth)

        kw = dict(priority=10, MeasPlaneShift=t.port_len / 2)
        p1 = fdtd.AddMSLPort(1, cu, [-w / 2, Y, s.h], [w / 2, Y + t.port_len, 0], 'y', 'z',
                             excite=-1, FeedShift=t.port_len / 6, **kw)
        p2 = fdtd.AddMSLPort(2, cu, [X, -w / 2, s.h], [X - t.port_len, w / 2, 0], 'x', 'z', **kw)
        p3 = fdtd.AddMSLPort(3, cu, [-X, -w / 2, s.h], [-X + t.port_len, w / 2, 0], 'x', 'z', **kw)
        self.ports = [p1, p2, p3]
        # de-embedding distances from each port start to its reference plane
        self.shift = [y_s - Y, X - t.x_ref, X - t.x_ref]
        self.fdtd, self.csx, self.mesh = fdtd, csx, mesh
        self.geom = dict(w=w, ws=ws, ls=ls, X=X, Y=Y, y_s=y_s, y_j=y_j)

        n = [len(mesh.GetLines(dd)) for dd in 'xyz']
        print('T-junction: w50 %.3f mm, stem %.1f Ω w %.3f × %.3f mm' % (w, t.z_s, ws, ls))
        print('Mesh: %d x %d x %d = %.2f M cells' % (*n, np.prod(n) / 1e6))
        os.makedirs(self.sim_path, exist_ok=True)
        csx.Write2XML(os.path.join(self.sim_path, 'model.xml'))
        return self

    def run(self, **kw):
        kw.setdefault('verbose', 1)
        self.fdtd.Run(self.sim_path, cleanup=True, **kw)

    def sparams(self, span=1.5e9, n=601):
        f = np.linspace(self.cfg.f0 - span, self.cfg.f0 + span, n)
        z = self.tee.z_line
        for p, sh in zip(self.ports, self.shift):
            p.CalcPort(self.sim_path, f, ref_impedance=z, ref_plane_shift=sh)
        p1 = self.ports[0]
        s = {'f': f,
             'S11': p1.uf_ref / p1.uf_inc,
             'S21': self.ports[1].uf_ref / p1.uf_inc,
             'S31': self.ports[2].uf_ref / p1.uf_inc}
        return TJunctionResult(**s, z0=z, x_ref=self.tee.x_ref)

    def plot_geometry(self, out_path=None):
        g, t = self.geom, self.tee
        fig, ax = plt.subplots(figsize=(7, 6), num='T geometry', clear=True)
        for x in self.mesh.GetLines('x'):
            ax.axvline(x, color='0.88', lw=0.3, zorder=0)
        for y in self.mesh.GetLines('y'):
            ax.axhline(y, color='0.88', lw=0.3, zorder=0)
        cu = '#c8a24a'
        ax.add_patch(plt.Rectangle((-g['X'], -g['w'] / 2), 2 * g['X'], g['w'], color=cu))
        ax.add_patch(plt.Rectangle((-g['ws'] / 2, g['y_s']), g['ws'], g['ls'], color='#b03a2e'))
        ax.add_patch(plt.Rectangle((-g['w'] / 2, g['Y']), g['w'], g['y_s'] - g['Y'], color=cu))
        for xr in (-t.x_ref, t.x_ref):
            ax.axvline(xr, color='C0', ls=':', lw=1)
        ax.axhline(g['y_s'], color='C0', ls=':', lw=1, label='reference planes')
        ax.set_xlim(-g['X'] - 0.5, g['X'] + 0.5)
        ax.set_ylim(g['Y'] - 0.5, 1.5)
        ax.set_aspect('equal')
        ax.set_title('T-junction: stem %.1f Ω, %.3f × %.3f mm' % (t.z_s, g['ws'], g['ls']), fontsize=9)
        ax.legend(fontsize=8)
        ax.set_xlabel('x (mm)')
        ax.set_ylabel('y (mm)')
        if out_path:
            fig.savefig(out_path, dpi=150)
        return fig


class TJunctionResult:
    def __init__(self, f, S11, S21, S31, z0=50.0, x_ref=1.0):
        self.f, self.S11, self.S21, self.S31 = f, S11, S21, S31
        self.z0, self.x_ref = z0, x_ref

    @staticmethod
    def db(x):
        return 20 * np.log10(np.abs(x))

    def summary(self, f0=24.125e9):
        at = lambda y: float(np.interp(f0, self.f, y))
        bw = band_edges(self.f, self.db(self.S11) < -20)
        imb_db = self.db(self.S21) - self.db(self.S31)
        imb_ph = np.rad2deg(np.angle(self.S21 / self.S31))
        m = (self.f >= ISM_BAND[0]) & (self.f <= ISM_BAND[1])
        return {'S11_dB_at_F0': at(self.db(self.S11)),
                'S11_max_in_ISM_dB': float(self.db(self.S11)[m].max()),
                'BW_S11_-20dB_GHz': None if bw is None else [b / 1e9 for b in bw],
                'S21_dB_at_F0': at(self.db(self.S21)), 'S31_dB_at_F0': at(self.db(self.S31)),
                'amp_imbalance_dB_at_F0': at(imb_db),
                'phase_imbalance_deg_at_F0': at(imb_ph),
                'S21_phase_deg_at_F0': at(np.rad2deg(np.angle(self.S21))),
                'insertion_loss_dB_at_F0': at(-10 * np.log10(np.abs(self.S21) ** 2 + np.abs(self.S31) ** 2))}

    def plot(self, out_path=None):
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.5), num='T S-params', clear=True)
        fg = self.f / 1e9
        shade_band(a1)
        a1.plot(fg, self.db(self.S11), 'k-', lw=2, label='$|S_{11}|$')
        a1.plot(fg, self.db(self.S21), 'C0-', lw=2, label='$|S_{21}|$')
        a1.plot(fg, self.db(self.S31), 'C1--', lw=2, label='$|S_{31}|$')
        a1.axhline(-3.01, color='0.5', lw=0.8)
        a1.axhline(-20, color='C3', ls='--', lw=1, label='−20 dB')
        a1.set_ylim(-40, 0)
        a1.set_xlabel('Frequency (GHz)')
        a1.set_ylabel('dB')
        a1.set_title('T-junction S-parameters (Z0 = %g Ω)' % self.z0)
        a1.grid(alpha=0.4)
        a1.legend(fontsize=8)
        shade_band(a2)
        a2.plot(fg, self.db(self.S21) - self.db(self.S31), 'C0-', lw=2, label='amplitude (dB)')
        a2b = a2.twinx()
        a2b.plot(fg, np.rad2deg(np.angle(self.S21 / self.S31)), 'C3--', lw=2, label='phase (deg)')
        a2.set_xlabel('Frequency (GHz)')
        a2.set_ylabel('S21/S31 amplitude imbalance (dB)')
        a2b.set_ylabel('S21/S31 phase imbalance (deg)')
        a2.set_title('Output balance')
        a2.grid(alpha=0.4)
        fig.tight_layout()
        if out_path:
            fig.savefig(out_path, dpi=150)
        return fig

    def to_touchstone(self, path):
        """Writes the excited column (S11, S21, S31) as a 3-port file with
        the unknown columns set to zero — fine for plotting, not for cascading."""
        with open(path, 'w') as fh:
            fh.write('! T-junction, port 1 excited only: columns 2/3 are not computed\n')
            fh.write('# Hz S RI R %g\n' % self.z0)
            for i, fi in enumerate(self.f):
                col = [self.S11[i], self.S21[i], self.S31[i]]
                rows = [[col[r], 0, 0] for r in range(3)]
                vals = ' '.join('%.6e %.6e' % (v.real, v.imag) for r in rows for v in np.atleast_1d(r).astype(complex))
                fh.write('%.6e %s\n' % (fi, vals))
