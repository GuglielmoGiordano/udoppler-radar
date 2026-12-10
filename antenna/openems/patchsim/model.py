# -*- coding: utf-8 -*-
"""openEMS model of a probe-fed patch on a grounded substrate.

    model = PatchModel(CPPatch(), Substrate(), SimSettings(), sim_path)
    model.build()            # geometry, port, mesh, NF2FF box
    model.plot_geometry()    # check the mesh before spending minutes on FDTD
    model.run()              # FDTD
    s11 = model.s11()        # -> S11Result
    ar  = model.axial_ratio(s11)   # -> AxialRatioResult
    pat = model.pattern(s11)       # -> PatternResult
"""
import os
from dataclasses import dataclass, asdict

import numpy as np
import matplotlib.pyplot as plt

from .geometry import CPPatch, Substrate, graded_lines
from .results import S11Result, AxialRatioResult, PatternResult

C0 = 299792458.0
EPS0 = 1 / (4e-7 * np.pi * C0 ** 2)


@dataclass
class SimSettings:
    """FDTD excitation, mesh and stop criteria. Lengths in mm."""
    f0: float = 24.125e9           # centre frequency
    fc: float = 4.0e9              # Gaussian pulse covers f0 ± fc (20 dB corner)
    end_criteria: float = 1e-4     # stop when energy decayed by 40 dB
    max_timesteps: int = 300000    # safety cap: a high-Q patch rings for a while
    patch_res: float = 0.05        # mm, fine mesh on the patch (resolves the cuts)
    sub_cells_z: int = 4           # cells across the substrate thickness
    pml_cells: int = 8
    growth: float = 1.4            # max mesh grading ratio
    copper_loss: bool = False      # True: 35 µm copper sheets instead of PEC
    cu_sigma: float = 5.8e7        # S/m
    cu_t: float = 35e-6            # m
    unit: float = 1e-3             # drawing unit (mm)

    @property
    def lambda0_min(self):         # shortest free-space wavelength, mm
        return C0 / (self.f0 + self.fc) / self.unit

    @property
    def air_res(self):
        return self.lambda0_min / 20

    def sub_res(self, eps_r):
        return self.air_res / np.sqrt(eps_r)

    @property
    def margin(self):              # λ0/2 air around the board
        return C0 / self.f0 / self.unit / 2


class PatchModel:
    """Builds, runs and post-processes one patch in openEMS."""

    def __init__(self, patch=None, substrate=None, settings=None, sim_path=None):
        self.patch = patch or CPPatch()
        self.sub = substrate or Substrate()
        self.cfg = settings or SimSettings()
        self.sim_path = sim_path or os.path.join(
            os.path.expanduser('~'), 'openEMS_sims', 'cp_patch_24ghz')
        self.fdtd = self.csx = self.mesh = self.port = self.nf2ff = None

    # ------------------------------------------------------------------------------
    def build(self):
        from CSXCAD import ContinuousStructure      # imported here so geometry/plots
        from openEMS import openEMS                 # work without openEMS installed

        p, s, c = self.patch, self.sub, self.cfg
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

        # materials and shapes
        sub = self.csx.AddMaterial(s.name, epsilon=s.eps_r, kappa=s.kappa(c.f0, EPS0))
        sub.AddBox([-hs, -hs, 0], [hs, hs, s.h], priority=0)
        if c.copper_loss:
            patch = self.csx.AddConductingSheet('patch', conductivity=c.cu_sigma, thickness=c.cu_t)
            gnd = self.csx.AddConductingSheet('gnd', conductivity=c.cu_sigma, thickness=c.cu_t)
        else:
            patch = self.csx.AddMetal('patch')     # PEC
            gnd = self.csx.AddMetal('gnd')
        px, py = p.outline()
        patch.AddPolygon([px, py], norm_dir='z', elevation=s.h, priority=10)
        gnd.AddBox([-hs, -hs, 0], [hs, hs, 0], priority=10)

        # feed: vertical lumped port ground → patch
        fx, fy = p.feed_xy
        self.port = self.fdtd.AddLumpedPort(1, p.feed_R, [fx, fy, 0], [fx, fy, s.h],
                                            'z', excite=1.0, priority=5)

        # mesh: lines exactly on patch edges, centre-lines and feed; thirds-rule
        # lines just outside the edges; graded fill elsewhere
        xs = graded_lines([-a, 0, fx, a], c.patch_res)
        ys = graded_lines([-a, 0, fy, a], c.patch_res)
        extra = [-a - c.patch_res, a + c.patch_res, -hs, hs, -box_xy, box_xy]
        self.mesh.AddLine('x', np.concatenate([xs, extra]))
        self.mesh.AddLine('y', np.concatenate([ys, extra]))
        self.mesh.AddLine('z', np.linspace(0, s.h, c.sub_cells_z + 1))
        self.mesh.AddLine('z', [z_bot, z_top])
        self.mesh.SmoothMeshLines('x', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('y', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('z', c.air_res, c.growth)

        self.nf2ff = self.fdtd.CreateNF2FFBox()     # auto-placed inside the PML

        n = [len(self.mesh.GetLines(d)) for d in 'xyz']
        print('Mesh: %d x %d x %d = %.2f M cells' % (*n, np.prod(n) / 1e6))
        os.makedirs(self.sim_path, exist_ok=True)
        # for AppCSXCAD (3-D viewer) once it is built
        self.csx.Write2XML(os.path.join(self.sim_path, 'model.xml'))
        return self

    def run(self, **kw):
        """Run FDTD. Extra kwargs go to openEMS (e.g. numThreads=8)."""
        kw.setdefault('verbose', 1)
        self.fdtd.Run(self.sim_path, cleanup=True, **kw)

    # ------------------------------------------------------------------------------
    # results
    def s11(self, span=1.5e9, n=1201):
        f = np.linspace(self.cfg.f0 - span, self.cfg.f0 + span, n)
        return S11Result.from_port(self.port, self.sim_path, f)

    def axial_ratio(self, s11, span=0.75e9, n=61, theta=0.0, phi=0.0):
        f = np.linspace(self.cfg.f0 - span, self.cfg.f0 + span, n)
        return AxialRatioResult.from_nf2ff(self.nf2ff, self.sim_path, f, s11, theta, phi)

    def pattern(self, s11, freq=None, phi=(0.0, 90.0)):
        return PatternResult.from_nf2ff(self.nf2ff, self.sim_path,
                                        freq or self.cfg.f0, s11, phi=phi)

    def parameters(self):
        return {'patch': self.patch.as_dict(), 'substrate': asdict(self.sub),
                'settings': {k: v for k, v in asdict(self.cfg).items()}}

    # ------------------------------------------------------------------------------
    def plot_geometry(self, out_path=None):
        """Top view (patch, feed, xy-mesh) and z-mesh grading."""
        p, s = self.patch, self.sub
        a = p.L / 2
        px, py = p.outline()
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 5), num='Geometry & mesh', clear=True)
        if self.mesh is not None:
            for x in self.mesh.GetLines('x'):
                ax1.axvline(x, color='0.85', lw=0.4, zorder=0)
            for y in self.mesh.GetLines('y'):
                ax1.axhline(y, color='0.85', lw=0.4, zorder=0)
            zl = np.array(self.mesh.GetLines('z'))
            ax2.plot(zl[:-1], np.diff(zl), '.-')
            ax2.set_title('z-mesh grading: %d lines' % len(zl), fontsize=9)
        ax1.fill(px, py, color='#c8a24a', alpha=0.8, label='patch (Cu)')
        if getattr(self, 'feed', None) is None:      # probe-fed model only
            ax1.plot(*p.feed_xy, 'o', color='C3', label='feed (lumped port)')
        ax1.set_xlim(-1.6 * a, 1.6 * a)
        ax1.set_ylim(-1.6 * a, 1.6 * a)
        ax1.set_aspect('equal')
        ax1.set_xlabel('x (mm)')
        ax1.set_ylabel('y (mm)')
        ax1.set_title('L = %.3f mm, cut = %.2f mm, feed @ x = %.2f mm'
                      % (p.L, p.cut, p.feed_offset), fontsize=9)
        ax1.legend(loc='upper left', fontsize=8)
        ax2.axvspan(0, s.h, color='C2', alpha=0.2, label=s.name)
        ax2.set_xlabel('z (mm)')
        ax2.set_ylabel('cell size Δz (mm)')
        ax2.grid(True, alpha=0.4)
        ax2.legend(fontsize=8)
        fig.tight_layout()
        if out_path:
            fig.savefig(out_path, dpi=150)
        return fig
