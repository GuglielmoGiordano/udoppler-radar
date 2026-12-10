"""Microstrip line synthesis and loss on a thin RF laminate (pure numpy).

Used by ``feed_tradestudy.py`` to put numbers on the feed-network options of the
4x4 patch array. Closed-form models, good to ~10 % for loss; the openEMS array model
replaces them later (open item O-5 in docs/requirements_flowdown.md).

* Z0, eps_eff:   Hammerstad & Jensen (1980), zero strip thickness, quasi-static.
* conductor loss: Bahl & Trivedi closed form (finite strip thickness), times the
                  Groiss surface-roughness factor.
* dielectric loss: standard filling-factor formula.

All lengths in mm, frequencies in Hz, loss in dB/mm.
"""
from __future__ import annotations

import numpy as np

C0 = 299_792_458.0
MU0 = 4e-7 * np.pi
ETA0 = 376.730313
SIGMA_CU = 5.8e7          # S/m, annealed copper


def eps_eff(w, h, er):
    u = np.asarray(w) / h
    a = (1 + np.log((u ** 4 + (u / 52) ** 2) / (u ** 4 + 0.432)) / 49
         + np.log(1 + (u / 18.1) ** 3) / 18.7)
    b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    return (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a * b)


def z0_air(w, h):
    u = np.asarray(w) / h
    f = 6 + (2 * np.pi - 6) * np.exp(-(30.666 / u) ** 0.7528)
    return ETA0 / (2 * np.pi) * np.log(f / u + np.sqrt(1 + (2 / u) ** 2))


def z0(w, h, er):
    return z0_air(w, h) / np.sqrt(eps_eff(w, h, er))


def width(z, h, er):
    """Strip width (mm) for impedance z (ohm), by bisection."""
    lo, hi = 1e-4 * h, 100 * h
    for _ in range(80):
        mid = np.sqrt(lo * hi)
        lo, hi = (mid, hi) if z0(mid, h, er) > z else (lo, mid)
    return float(np.sqrt(lo * hi))


def lambda_g(w, h, er, f):
    """Guided wavelength (mm)."""
    return C0 / f / np.sqrt(eps_eff(w, h, er)) * 1e3


def roughness_groiss(f, rq_um):
    """Groiss factor K = 1 + exp(-(delta / 2 Rq)^1.6); saturates at 2 when Rq >> delta."""
    delta = np.sqrt(1 / (np.pi * f * MU0 * SIGMA_CU))
    return 1 + np.exp(-(delta / (2 * rq_um * 1e-6)) ** 1.6)


def alpha_c(w, h, er, f, rq_um=2.8, t=0.035):
    """Conductor loss, dB/mm: Bahl & Trivedi (1977) closed form with strip thickness t,
    times the Groiss roughness factor (both the strip underside and the ground are rough)."""
    rs = np.sqrt(np.pi * f * MU0 / SIGMA_CU) * roughness_groiss(f, rq_um)
    u = w / h
    b = h if u >= 1 / (2 * np.pi) else 2 * np.pi * w
    if u >= 1 / (2 * np.pi):
        we = w + 1.25 * t / np.pi * (1 + np.log(2 * h / t))
    else:
        we = w + 1.25 * t / np.pi * (1 + np.log(4 * np.pi * w / t))
    a = 1 + h / we * (1 + np.log(2 * b / t) / np.pi)
    zz, ee, hm = z0(w, h, er), eps_eff(w, h, er), h * 1e-3
    x = we / h
    wide = 6.1e-5 * a * rs * zz * ee / hm * (x + 0.667 * x / (x + 1.444))
    if u <= 1:   # narrow-strip branch; take the larger of the two (conservative, no jump at w = h)
        db_per_m = max(1.38 * a * rs / (hm * zz) * (32 - x ** 2) / (32 + x ** 2), wide)
    else:
        db_per_m = wide
    return db_per_m * 1e-3


def alpha_d(w, h, er, f, tand):
    """Dielectric loss, dB/mm."""
    ee = eps_eff(w, h, er)
    k0 = 2 * np.pi * f / C0
    return 8.686 * k0 * er * (ee - 1) * tand / (2 * np.sqrt(ee) * (er - 1)) * 1e-3


def alpha(w, h, er, f, tand, rq_um=2.8, t=0.035):
    return alpha_c(w, h, er, f, rq_um, t) + alpha_d(w, h, er, f, tand)
