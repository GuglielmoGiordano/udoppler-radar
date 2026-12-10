# -*- coding: utf-8 -*-
"""Microstrip feed: line synthesis (Hammerstad-Jensen) and the edge-feed layout.

Pure Python + numpy. Lengths in mm.
"""
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

C0 = 299792458.0


# -----------------------------------------------------------------------------
# quasi-static microstrip formulas (zero metal thickness, Hammerstad-Jensen)
# -----------------------------------------------------------------------------
def msl_eps_eff(w, h, eps_r):
    u = w / h
    a = 1 + np.log((u ** 4 + (u / 52) ** 2) / (u ** 4 + 0.432)) / 49 \
        + np.log(1 + (u / 18.1) ** 3) / 18.7
    b = 0.564 * ((eps_r - 0.9) / (eps_r + 3)) ** 0.053
    return (eps_r + 1) / 2 + (eps_r - 1) / 2 * (1 + 10 / u) ** (-a * b)


def msl_z0(w, h, eps_r):
    u = w / h
    f = 6 + (2 * np.pi - 6) * np.exp(-(30.666 / u) ** 0.7528)
    z_air = 60 * np.log(f / u + np.sqrt(1 + (2 / u) ** 2))
    return z_air / np.sqrt(msl_eps_eff(w, h, eps_r))


def msl_width(z0, h, eps_r):
    """Line width (same unit as h) for characteristic impedance z0 (bisection)."""
    lo, hi = 1e-4 * h, 100 * h
    for _ in range(100):
        mid = np.sqrt(lo * hi)
        if msl_z0(mid, h, eps_r) > z0:
            lo = mid
        else:
            hi = mid
    return np.sqrt(lo * hi)


def msl_quarter_wave(w, h, eps_r, f):
    """λg/4 (mm) of a line of width w at frequency f (quasi-static ε_eff)."""
    return C0 / f / np.sqrt(msl_eps_eff(w, h, eps_r)) / 4 * 1e3


# -----------------------------------------------------------------------------
@dataclass
class MicrostripFeed:
    """Edge feed entering the patch from +x, on the y = 0 centre-line.

    Layout, from the patch edge outward:
        patch edge | transformer (z_t, len_t) | z_line feed line ... port (at board edge)

    ``z_t=None`` → no transformer: the feed line touches the patch edge directly.
    That is the configuration used to *measure* the edge impedance (reference
    plane de-embedded to the patch edge).
    ``len_t=None`` → λg/4 at f0 from the quasi-static formula (a starting value).
    ``min_width`` is the fab limit; narrower lines are flagged, not silently built.
    """
    z_line: float = 50.0
    z_t: Optional[float] = None
    len_t: Optional[float] = None
    port_len: float = 1.5          # mm, length of the MSL port section
    min_width: float = 0.10        # mm, typical PCB fab minimum (4 mil)
    widths: dict = field(default_factory=dict, repr=False)

    def resolve(self, h, eps_r, f0):
        """Compute line widths and transformer length for this substrate."""
        self.widths = {'line': msl_width(self.z_line, h, eps_r)}
        if self.z_t is not None:
            self.widths['transformer'] = msl_width(self.z_t, h, eps_r)
            if self.len_t is None:
                self.len_t = msl_quarter_wave(self.widths['transformer'], h, eps_r, f0)
        for name, w in self.widths.items():
            if w < self.min_width:
                print('WARNING: %s width %.3f mm is below the fab limit %.3f mm'
                      % (name, w, self.min_width))
        return self

    def as_dict(self):
        return dict(z_line=self.z_line, z_t=self.z_t, len_t=self.len_t,
                    widths_mm={k: round(float(v), 4) for k, v in self.widths.items()})
