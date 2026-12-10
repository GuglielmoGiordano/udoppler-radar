# -*- coding: utf-8 -*-
"""Geometry descriptions: substrate and corner-truncated CP patch.

Pure Python + numpy (no openEMS import), so geometry can be checked and plotted
without the solver installed. All lengths in mm.
"""
from dataclasses import dataclass

import numpy as np


@dataclass
class Substrate:
    """Dielectric layer with a ground plane underneath (z = 0 .. h)."""
    eps_r: float = 3.66          # Rogers RO4350B (design value)
    tan_d: float = 0.0037
    h: float = 0.168             # mm
    size: float = 12.0           # mm, square board/ground edge length
    name: str = 'RO4350B'

    def kappa(self, f0, eps0):
        """Equivalent conductivity (S/m) giving tanδ exactly at f0."""
        return 2 * np.pi * f0 * eps0 * self.eps_r * self.tan_d


@dataclass
class CPPatch:
    """Single-feed, corner-truncated square patch (circular polarization).

    The square spans [-L/2, L/2]². Two opposite corners are cut by isosceles
    triangles with legs ``cut``. ``diagonal=+1`` cuts the (+,+) and (-,-)
    corners; ``-1`` the other two (this flips RHCP <-> LHCP). The probe feed sits
    on the +x centre-line at ``feed_offset`` from the centre.

    Defaults are first-pass estimates (TUNE):
      * L    from the transmission-line model at 24.125 GHz (εeff ≈ 3.37, ΔL ≈ 0.08)
      * cut  from ΔS/S = cut²/L² ≈ 1/(2·Q0) with Q0 ≈ 40
      * feed from the cavity model for ≈ 50 Ω (edge R ≈ 400–700 Ω)
    """
    L: float = 3.22
    cut: float = 0.35
    diagonal: int = +1
    feed_offset: float = 0.40
    feed_R: float = 50.0

    def outline(self):
        """Closed polygon (x, y) arrays of the patch outline."""
        a, c = self.L / 2, self.cut
        if c <= 0:  # plain square: linear-pol reference
            pts = [(-a, -a), (a, -a), (a, a), (-a, a)]
        else:
            pts = [(-a + c, -a), (a, -a), (a, a - c), (a - c, a), (-a, a), (-a, -a + c)]
        pts = np.array(pts, dtype=float)
        if self.diagonal < 0:      # mirror in y → cut the other diagonal
            pts[:, 1] *= -1
            pts = pts[::-1]
        pts = np.vstack([pts, pts[:1]])
        return pts[:, 0], pts[:, 1]

    @property
    def feed_xy(self):
        return self.feed_offset, 0.0

    def as_dict(self):
        return dict(L=self.L, cut=self.cut, diagonal=self.diagonal,
                    feed_offset=self.feed_offset, feed_R=self.feed_R)


def graded_lines(breakpoints, res):
    """Mesh lines through all ``breakpoints`` with spacing <= ``res``.

    Every breakpoint lands exactly on a line (port, patch edges, centre-line), so
    no sliver cell appears from adding a line 1 µm next to another one.
    """
    bp = np.unique(np.round(np.asarray(breakpoints, dtype=float), 6))
    lines = [bp[0]]
    for x0, x1 in zip(bp[:-1], bp[1:]):
        n = max(1, int(np.ceil((x1 - x0) / res - 1e-9)))
        lines.extend(np.linspace(x0, x1, n + 1)[1:])
    return np.array(lines)
