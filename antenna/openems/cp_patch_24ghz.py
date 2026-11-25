# -*- coding: utf-8 -*-
"""
Single circularly polarized (CP) microstrip patch at 24 GHz — openEMS FDTD model
==============================================================================

Part of the µDoppler-Radar project (24 GHz FMCW anti-drone radar). This is step 1 of
the antenna design flow in ``antenna/design_notes.md``: characterize ONE CP element
before building the 4x4 array.

What it models
--------------
* Corner-truncated square patch (single-feed CP) on Rogers RO4350B,
  εr = 3.66, tanδ = 0.0037, h = 0.168 mm, finite ground plane.
* Fed by a 50 Ω lumped port between ground and patch (an idealized probe feed),
  placed on the x-axis, i.e. along a patch centre-line. The two truncated corners
  sit on one diagonal, which splits the TM010/TM001 modes and makes them radiate
  in quadrature → CP.

What it computes (all plots go to ``results/antenna/cp_patch/``)
----------------------------------------------------------------
1. ``s11.png``            |S11| (dB) with the 24.00–24.25 GHz ISM band shaded
2. ``zin.png``            input impedance Re/Im (Ω) and Smith chart
3. ``axial_ratio.png``    broadside axial ratio (dB) and RHCP/LHCP gain vs frequency
4. ``pattern.png``        gain cuts (φ = 0°, 90°) at 24.125 GHz: total, RHCP, LHCP
5. ``geometry_mesh.png``  top view of the patch with the FDTD mesh (check this first!)
6. ``cp_patch_s11.s1p``   Touchstone file (open in scikit-rf, ADS, QUCS ...)
7. ``summary.json``       key numbers (resonance, bandwidths, AR, gain, efficiency)

How to run
----------
Use the dedicated openEMS venv (Python 3.12) built in ``~/opt/openEMS/venv``.

Terminal (from the repo root)::

    source ~/opt/openEMS/venv/bin/activate
    python antenna/openems/cp_patch_24ghz.py --preview    # geometry + mesh only, 2 s
    python antenna/openems/cp_patch_24ghz.py              # full run (FDTD + post-proc)
    python antenna/openems/cp_patch_24ghz.py --postproc   # re-plot without re-simulating

Spyder 6 (standalone, interpreter = ~/opt/openEMS/venv/bin/python):
open this file, set ``RUN_MODE`` below (or use Run > Configuration per file >
"Command line options": ``--preview`` / ``--postproc``) and press F5.

Expected runtime: a few minutes on an Apple-silicon laptop (~1.5 M cells). The raw
FDTD data (~100–300 MB) goes to ``~/openEMS_sims/cp_patch_24ghz`` — outside the repo.

ASSUMPTIONS — all marked "TUNE" below; they are starting points, not final values
---------------------------------------------------------------------------------
* Patch side L = 3.22 mm: transmission-line model for a square patch at 24.125 GHz
  (εeff ≈ 3.37, ΔL ≈ 0.08 mm). The rectangular W ≈ 4.1 mm in design_notes.md is the
  linear-pol "efficient radiator" width; a single-feed CP patch must be (nearly) square.
* Corner cut c = 0.35 mm (triangle legs). Removed area ΔS = c² must be ≈ S/(2·Q0);
  with Q0 ≈ 40 for this thin substrate → c ≈ 0.36 mm. Q0 is an estimate → sweep c.
* Feed offset 0.40 mm from centre: cavity-model estimate for 50 Ω, assuming an edge
  resistance of ~400–700 Ω (thin, narrow patch). Sweep 0.3–0.6 mm.
* Lumped port = ideal probe. The real board feeds via GCPW → microstrip (inset feed
  or λ/4 transformer); that transition is modelled in a later step.
* Conductors are PEC by default (set USE_COPPER_LOSS = True for 35 µm copper).

Expected physics (sanity check): this substrate is only h/λ0 ≈ 0.014 thick, so the
single element has ≈1 % impedance bandwidth and an even narrower AR < 3 dB band
(~0.3–0.5 %, i.e. ~100 MHz). Not covering the full 250 MHz ISM band with ONE element
is expected — it is exactly why the array uses sequential rotation (0/90/180/270°).

Author: Guglielmo Giordano · openEMS 0.37 / CSXCAD 0.7 · Python 3.12
"""

import argparse
import json
import os

import numpy as np
import matplotlib.pyplot as plt

from CSXCAD import ContinuousStructure
from openEMS import openEMS
from openEMS.physical_constants import C0, EPS0

# =============================================================================
# 0 · Run control
# =============================================================================
# 'full'     : build model, run FDTD, post-process
# 'preview'  : build model and save geometry/mesh plot only (no FDTD)
# 'postproc' : re-use the data in SIM_PATH, only post-process and plot
RUN_MODE = 'full'

SIM_PATH = os.path.join(os.path.expanduser('~'), 'openEMS_sims', 'cp_patch_24ghz')
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUT_DIR = os.path.join(REPO_ROOT, 'results', 'antenna', 'cp_patch')

# =============================================================================
# 1 · Design parameters (all lengths in mm — drawing unit set below)
# =============================================================================
UNIT = 1e-3                       # drawing unit: 1 mm

# --- frequency plan -----------------------------------------------------------
F0 = 24.125e9                     # centre of the 24 GHz ISM band
ISM_BAND = (24.00e9, 24.25e9)
FC = 4.0e9                        # Gaussian excitation: F0 ± FC (20 dB corner)

# --- substrate: Rogers RO4350B -----------------------------------------------
SUB_EPS_R = 3.66
SUB_TAN_D = 0.0037
SUB_H = 0.168                     # mm
SUB_SIZE = 12.0                   # mm, square substrate & ground (≈ 1 λ0)
SUB_CELLS_Z = 4                   # mesh cells across the substrate thickness

# --- patch --------------------------------------------------------------------
PATCH_L = 3.22                    # TUNE: square side → sets the CP centre frequency
CORNER_CUT = 0.35                 # TUNE: truncation leg → sets mode split / AR
CUT_DIAGONAL = +1                 # +1: cut (+,+)/(-,-) corners; -1: other diagonal
                                  #     (flipping the diagonal flips RHCP <-> LHCP)
FEED_OFFSET = 0.40                # TUNE: feed distance from centre along +x → match
FEED_R = 50.0                     # Ω, port reference impedance

USE_COPPER_LOSS = False           # True: 35 µm copper sheets instead of PEC
CU_SIGMA = 5.8e7                  # S/m
CU_T = 35e-6                      # m (1 oz)

# --- simulation settings ------------------------------------------------------
END_CRITERIA = 1e-4               # stop when energy has decayed by 40 dB
MAX_TIMESTEPS = 300000            # safety cap (high-Q patch rings for a while)
PATCH_RES = 0.05                  # mm, fine mesh on the patch (resolves the cuts)
LAMBDA0_MIN = C0 / (F0 + FC) / UNIT          # shortest free-space λ in mm
AIR_RES = LAMBDA0_MIN / 20                   # ≈ 0.53 mm
SUB_RES = LAMBDA0_MIN / 20 / np.sqrt(SUB_EPS_R)  # ≈ 0.28 mm inside the dielectric
PML_CELLS = 8
MARGIN = C0 / F0 / UNIT / 2                  # λ0/2 air margin around the board


# =============================================================================
# 2 · Geometry helpers
# =============================================================================
def patch_outline(L, c, diagonal=+1):
    """Corner-truncated square patch outline as (x, y) arrays, closed polygon.

    The square spans [-L/2, L/2]². Two opposite corners are cut by isosceles
    triangles with legs ``c``. ``diagonal=+1`` cuts the (+,+) and (-,-) corners.
    """
    a = L / 2
    if c <= 0:                    # plain square (linear-pol reference)
        pts = [(-a, -a), (a, -a), (a, a), (-a, a)]
    else:
        pts = [(-a + c, -a), (a, -a), (a, a - c), (a - c, a), (-a, a), (-a, -a + c)]
    pts = np.array(pts)
    if diagonal < 0:              # mirror y → cut the other diagonal
        pts[:, 1] *= -1
        pts = pts[::-1]
    pts = np.vstack([pts, pts[:1]])   # close the polygon
    return pts[:, 0], pts[:, 1]


def graded_lines(breakpoints, res):
    """Mesh lines through all ``breakpoints`` with spacing <= ``res``.

    Every breakpoint lands exactly on a line (port, patch edges, centre-line),
    so we never create a sliver cell by adding a line 1 µm next to another.
    """
    bp = np.unique(np.round(np.asarray(breakpoints, dtype=float), 6))
    lines = [bp[0]]
    for x0, x1 in zip(bp[:-1], bp[1:]):
        n = max(1, int(np.ceil((x1 - x0) / res - 1e-9)))
        lines.extend(np.linspace(x0, x1, n + 1)[1:])
    return np.array(lines)


# =============================================================================
# 3 · Build the openEMS model
# =============================================================================
def build_model():
    fdtd = openEMS(NrTS=MAX_TIMESTEPS, EndCriteria=END_CRITERIA)
    fdtd.SetGaussExcite(F0, FC)
    fdtd.SetBoundaryCond(['PML_%d' % PML_CELLS] * 6)

    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    mesh = csx.GetGrid()
    mesh.SetDeltaUnit(UNIT)

    a = PATCH_L / 2
    s = SUB_SIZE / 2
    box_xy = s + MARGIN + PML_CELLS * AIR_RES
    box_z_top = SUB_H + MARGIN + PML_CELLS * AIR_RES
    box_z_bot = -(MARGIN + PML_CELLS * AIR_RES)

    # --- materials --------------------------------------------------------------
    # dielectric loss as an equivalent conductivity, exact at F0
    kappa = 2 * np.pi * F0 * EPS0 * SUB_EPS_R * SUB_TAN_D
    substrate = csx.AddMaterial('RO4350B', epsilon=SUB_EPS_R, kappa=kappa)
    substrate.AddBox([-s, -s, 0], [s, s, SUB_H], priority=0)

    if USE_COPPER_LOSS:
        patch = csx.AddConductingSheet('patch', conductivity=CU_SIGMA, thickness=CU_T)
        gnd = csx.AddConductingSheet('gnd', conductivity=CU_SIGMA, thickness=CU_T)
    else:
        patch = csx.AddMetal('patch')       # PEC
        gnd = csx.AddMetal('gnd')

    px, py = patch_outline(PATCH_L, CORNER_CUT, CUT_DIAGONAL)
    patch.AddPolygon([px, py], norm_dir='z', elevation=SUB_H, priority=10)
    gnd.AddBox([-s, -s, 0], [s, s, 0], priority=10)

    # --- feed: vertical lumped port from ground (z=0) to patch (z=h) -------------
    port = fdtd.AddLumpedPort(1, FEED_R, [FEED_OFFSET, 0, 0], [FEED_OFFSET, 0, SUB_H],
                              'z', excite=1.0, priority=5)

    # --- mesh -----------------------------------------------------------------------
    # x: fine & uniform-ish over the patch, with lines exactly on the edges and feed
    xs = graded_lines([-a, 0, FEED_OFFSET, a], PATCH_RES)
    ys = graded_lines([-a, 0, a], PATCH_RES)
    # "thirds rule" lines just outside the patch edges improve the fringing field
    xs = np.concatenate([xs, [-a - PATCH_RES, a + PATCH_RES]])
    ys = np.concatenate([ys, [-a - PATCH_RES, a + PATCH_RES]])
    mesh.AddLine('x', np.concatenate([xs, [-s, s, -box_xy, box_xy]]))
    mesh.AddLine('y', np.concatenate([ys, [-s, s, -box_xy, box_xy]]))
    mesh.AddLine('z', np.linspace(0, SUB_H, SUB_CELLS_Z + 1))
    mesh.AddLine('z', [box_z_bot, box_z_top])

    # fill the gaps with a graded mesh (max growth ratio 1.4)
    mesh.SmoothMeshLines('x', SUB_RES, 1.4)
    mesh.SmoothMeshLines('y', SUB_RES, 1.4)
    mesh.SmoothMeshLines('z', AIR_RES, 1.4)

    # --- near-field → far-field box (auto-placed inside the PML) ----------------------
    nf2ff = fdtd.CreateNF2FFBox()

    n_cells = np.prod([len(mesh.GetLines(d)) for d in 'xyz'])
    print('Mesh: %d x %d x %d = %.2f M cells' % (
        len(mesh.GetLines('x')), len(mesh.GetLines('y')), len(mesh.GetLines('z')),
        n_cells / 1e6))
    return fdtd, csx, mesh, port, nf2ff


# =============================================================================
# 4 · Plots and post-processing helpers
# =============================================================================
def plot_geometry(mesh, out_dir):
    """Top view (xy) of patch, feed and FDTD mesh + side view of the z-mesh."""
    a = PATCH_L / 2
    px, py = patch_outline(PATCH_L, CORNER_CUT, CUT_DIAGONAL)
    xl, yl, zl = (np.array(mesh.GetLines(d)) for d in 'xyz')

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 5), num='Geometry & mesh')
    for x in xl:
        ax1.axvline(x, color='0.85', lw=0.4, zorder=0)
    for y in yl:
        ax1.axhline(y, color='0.85', lw=0.4, zorder=0)
    ax1.fill(px, py, color='#c8a24a', alpha=0.8, label='patch (Cu)')
    ax1.plot(FEED_OFFSET, 0, 'o', color='C3', label='feed (lumped port)')
    ax1.set_xlim(-1.6 * a, 1.6 * a)
    ax1.set_ylim(-1.6 * a, 1.6 * a)
    ax1.set_aspect('equal')
    ax1.set_xlabel('x (mm)')
    ax1.set_ylabel('y (mm)')
    ax1.set_title('Top view: L = %.2f mm, cut = %.2f mm, feed @ x = %.2f mm'
                  % (PATCH_L, CORNER_CUT, FEED_OFFSET), fontsize=9)
    ax1.legend(loc='upper left', fontsize=8)

    dz = np.diff(zl)
    ax2.plot(zl[:-1], dz, '.-')
    ax2.axvspan(0, SUB_H, color='C2', alpha=0.2, label='RO4350B')
    ax2.set_xlabel('z (mm)')
    ax2.set_ylabel('cell size Δz (mm)')
    ax2.set_title('z-mesh grading: %d lines' % len(zl), fontsize=9)
    ax2.grid(True, alpha=0.4)
    ax2.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'geometry_mesh.png'), dpi=150)


def circular_components(e_theta, e_phi):
    """Split far-field into RHCP / LHCP components (IEEE definition, e^{+jωt}).

    Unit vectors: û_R = (θ̂ − jφ̂)/√2, û_L = (θ̂ + jφ̂)/√2 for an outgoing wave
    (r̂ = θ̂ × φ̂). Same convention as openEMS' E_cprh/E_cplh, without its
    e^{±jφ} phase factor, which does not change the magnitudes.
    """
    e_r = (e_theta + 1j * e_phi) / np.sqrt(2)
    e_l = (e_theta - 1j * e_phi) / np.sqrt(2)
    return e_r, e_l


def axial_ratio_db(e_theta, e_phi):
    """Axial ratio (dB, >= 0) of the polarization ellipse from (Eθ, Eφ)."""
    e_r, e_l = circular_components(e_theta, e_phi)
    r, l = np.abs(e_r), np.abs(e_l)
    return 20 * np.log10((r + l) / np.maximum(np.abs(r - l), 1e-30))


def band_edges(f, mask):
    """Return (f_low, f_high) of the contiguous band around the best point, or None."""
    if not np.any(mask):
        return None
    idx = np.flatnonzero(mask)
    # split into contiguous runs, keep the widest one
    runs = np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1)
    best = max(runs, key=len)
    return float(f[best[0]]), float(f[best[-1]])


def write_touchstone(path, f, s11, z0):
    with open(path, 'w') as fh:
        fh.write('! Single CP patch 24 GHz, openEMS FDTD (udoppler-radar)\n')
        fh.write('# Hz S RI R %g\n' % z0)
        for fi, si in zip(f, s11):
            fh.write('%.6e %.9e %.9e\n' % (fi, si.real, si.imag))


def shade_ism(ax):
    ax.axvspan(ISM_BAND[0] / 1e9, ISM_BAND[1] / 1e9, color='C2', alpha=0.15,
               label='ISM 24.00–24.25 GHz')


def smith_axes(ax):
    """Minimal Smith-chart grid (constant r and x circles), no extra dependency."""
    t = np.linspace(0, 2 * np.pi, 400)
    for r in [0, 0.2, 0.5, 1, 2, 5]:
        ax.plot(r / (1 + r) + np.cos(t) / (1 + r), np.sin(t) / (1 + r), color='0.8', lw=0.6)
    for x in [0.2, 0.5, 1, 2, 5]:
        for sx in (x, -x):
            c = 1 + 1j / sx
            z = c + np.exp(1j * t) / abs(sx)
            z[np.abs(z) > 1.0001] = np.nan          # keep only the arc inside |Γ|<=1
            ax.plot(z.real, z.imag, color='0.8', lw=0.6)
    ax.axhline(0, color='0.8', lw=0.6)
    ax.set_xlim(-1.05, 1.05)
    ax.set_ylim(-1.05, 1.05)
    ax.set_aspect('equal')
    ax.axis('off')


def post_process(port, nf2ff, out_dir):
    summary = {}

    # ---------- port quantities: S11, Zin -------------------------------------------
    f = np.linspace(F0 - 1.5e9, F0 + 1.5e9, 1201)
    port.CalcPort(SIM_PATH, f)           # reference impedance = port R (50 Ω)
    s11 = port.uf_ref / port.uf_inc
    s11_db = 20 * np.log10(np.abs(s11))
    zin = port.uf_tot / port.if_tot
    p_inc = np.real(port.P_inc)
    p_acc = np.real(port.P_acc)

    i_min = int(np.argmin(s11_db))
    bw10 = band_edges(f, s11_db < -10)
    summary['f_min_S11_GHz'] = f[i_min] / 1e9
    summary['S11_min_dB'] = float(s11_db[i_min])
    summary['BW_S11_-10dB_GHz'] = None if bw10 is None else [b / 1e9 for b in bw10]
    for fk in (ISM_BAND[0], F0, ISM_BAND[1]):
        summary['S11_dB_at_%.3fGHz' % (fk / 1e9)] = float(np.interp(fk, f, s11_db))
    summary['Zin_at_F0_ohm'] = [float(np.interp(F0, f, zin.real)),
                                float(np.interp(F0, f, zin.imag))]

    write_touchstone(os.path.join(out_dir, 'cp_patch_s11.s1p'), f, s11, FEED_R)

    fig, ax = plt.subplots(num='S11', figsize=(7, 4.5))
    shade_ism(ax)
    ax.plot(f / 1e9, s11_db, 'k-', lw=2, label='$|S_{11}|$')
    ax.axhline(-10, color='C3', ls='--', lw=1, label='−10 dB')
    ax.set_xlabel('Frequency (GHz)')
    ax.set_ylabel('$|S_{11}|$ (dB)')
    ax.set_title('Single CP patch on RO4350B (h = %.3f mm) — input match' % SUB_H)
    ax.grid(True, alpha=0.4)
    ax.set_xmargin(0)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 's11.png'), dpi=150)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5), num='Zin',
                                   gridspec_kw={'width_ratios': [1.4, 1]})
    shade_ism(ax1)
    ax1.plot(f / 1e9, zin.real, 'k-', lw=2, label=r'$\Re\{Z_{in}\}$')
    ax1.plot(f / 1e9, zin.imag, 'C3--', lw=2, label=r'$\Im\{Z_{in}\}$')
    ax1.axhline(FEED_R, color='0.5', lw=0.8)
    ax1.set_xlabel('Frequency (GHz)')
    ax1.set_ylabel('Z (Ω)')
    ax1.set_title('Input impedance (two modes → CP "kink")')
    ax1.grid(True, alpha=0.4)
    ax1.set_xmargin(0)
    ax1.legend()
    smith_axes(ax2)
    ax2.plot(s11.real, s11.imag, 'k-', lw=1.5)
    in_band = (f >= ISM_BAND[0]) & (f <= ISM_BAND[1])
    ax2.plot(s11.real[in_band], s11.imag[in_band], 'C2-', lw=3, label='ISM band')
    ax2.legend(loc='lower left', fontsize=8)
    ax2.set_title('$S_{11}$ (Z0 = %g Ω)' % FEED_R)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'zin.png'), dpi=150)

    # ---------- broadside AR and CP gain vs frequency --------------------------------
    f_ff = np.linspace(F0 - 0.75e9, F0 + 0.75e9, 61)
    ff = nf2ff.CalcNF2FF(SIM_PATH, f_ff, [0.0], [0.0], outfile='nf2ff_broadside.h5',
                         read_cached=False)
    et = np.array([e[0, 0] for e in ff.E_theta])
    ep = np.array([e[0, 0] for e in ff.E_phi])
    ar_db = axial_ratio_db(et, ep)
    e_r, e_l = circular_components(et, ep)
    # Dmax here is the directivity at the only sampled direction (broadside)
    d_bs = np.asarray(ff.Dmax)
    e_tot2 = np.abs(et) ** 2 + np.abs(ep) ** 2
    pacc_ff = np.interp(f_ff, f, p_acc)
    pinc_ff = np.interp(f_ff, f, p_inc)
    eff_rad = np.asarray(ff.Prad) / pacc_ff                 # radiation efficiency
    g_r = 10 * np.log10(d_bs * np.abs(e_r) ** 2 / e_tot2 * eff_rad)   # dBic
    g_l = 10 * np.log10(d_bs * np.abs(e_l) ** 2 / e_tot2 * eff_rad)
    g_real = 10 * np.log10(d_bs * np.asarray(ff.Prad) / pinc_ff)       # realized, dBi

    sense = 'RHCP' if np.interp(F0, f_ff, g_r) > np.interp(F0, f_ff, g_l) else 'LHCP'
    i_ar = int(np.argmin(ar_db))
    ar3 = band_edges(f_ff, ar_db < 3)
    summary['polarization_sense'] = sense
    summary['AR_min_dB'] = float(ar_db[i_ar])
    summary['f_AR_min_GHz'] = f_ff[i_ar] / 1e9
    summary['AR_at_F0_dB'] = float(np.interp(F0, f_ff, ar_db))
    summary['BW_AR_3dB_GHz'] = None if ar3 is None else [b / 1e9 for b in ar3]
    summary['radiation_efficiency_at_F0'] = float(np.interp(F0, f_ff, eff_rad))

    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(7, 6.5), num='Axial ratio')
    shade_ism(ax1)
    ax1.plot(f_ff / 1e9, ar_db, 'k-o', ms=3, lw=2, label='AR @ broadside')
    ax1.axhline(3, color='C3', ls='--', lw=1, label='3 dB')
    ax1.set_ylim(0, 15)
    ax1.set_ylabel('Axial ratio (dB)')
    ax1.set_title('Circular polarization at broadside (θ = 0°)')
    ax1.grid(True, alpha=0.4)
    ax1.legend()
    shade_ism(ax2)
    ax2.plot(f_ff / 1e9, g_r, 'C0-', lw=2, label='RHCP gain (dBic)')
    ax2.plot(f_ff / 1e9, g_l, 'C1--', lw=2, label='LHCP gain (dBic)')
    ax2.plot(f_ff / 1e9, g_real, 'k:', lw=1.5, label='realized gain, total (dBi)')
    ax2.set_xlabel('Frequency (GHz)')
    ax2.set_ylabel('Gain (dB)')
    ax2.set_ylim(bottom=max(-20, np.nanmin([g_r.min(), g_l.min()]) - 2))
    ax2.grid(True, alpha=0.4)
    ax2.set_xmargin(0)
    ax2.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'axial_ratio.png'), dpi=150)

    # ---------- radiation pattern at F0 ----------------------------------------------
    theta = np.arange(-180.0, 180.0 + 1, 1.0)
    phi = [0.0, 90.0]
    ff = nf2ff.CalcNF2FF(SIM_PATH, F0, theta, phi, outfile='nf2ff_pattern.h5',
                         read_cached=False)
    et, ep = ff.E_theta[0], ff.E_phi[0]                     # shape (theta, phi)
    e2 = np.abs(et) ** 2 + np.abs(ep) ** 2
    eff0 = float(ff.Prad[0]) / float(np.interp(F0, f, p_acc))
    d_tot = ff.Dmax[0] * e2 / e2.max()                      # directivity pattern
    g_tot = d_tot * eff0                                    # IEEE gain pattern
    e_r, e_l = circular_components(et, ep)
    g_rhcp = g_tot * np.abs(e_r) ** 2 / e2
    g_lhcp = g_tot * np.abs(e_l) ** 2 / e2

    summary['directivity_at_F0_dBi'] = float(10 * np.log10(ff.Dmax[0]))
    summary['gain_at_F0_dBi'] = float(10 * np.log10(g_tot.max()))
    i0 = int(np.argmin(np.abs(theta)))
    summary['co_pol_gain_broadside_dBic'] = float(10 * np.log10(
        max(g_rhcp[i0, 0], g_lhcp[i0, 0])))
    summary['XPD_broadside_dB'] = float(abs(10 * np.log10(g_rhcp[i0, 0] / g_lhcp[i0, 0])))
    for k, name in enumerate(['phi0', 'phi90']):
        cut = 10 * np.log10(g_tot[:, k] / g_tot[:, k].max())
        main = np.abs(theta) <= 90
        hp = theta[main][cut[main] >= -3]
        summary['HPBW_%s_deg' % name] = float(hp.max() - hp.min()) if len(hp) else None

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), num='Pattern', sharey=True)
    for k, ax in enumerate(axes):
        ax.plot(theta, 10 * np.log10(g_tot[:, k]), 'k-', lw=2, label='total (dBi)')
        ax.plot(theta, 10 * np.log10(g_rhcp[:, k]), 'C0-', lw=1.5, label='RHCP (dBic)')
        ax.plot(theta, 10 * np.log10(g_lhcp[:, k]), 'C1--', lw=1.5, label='LHCP (dBic)')
        ax.set_xlabel('θ (deg)')
        ax.set_title('φ = %g° cut @ %.3f GHz' % (phi[k], F0 / 1e9))
        ax.set_xlim(-180, 180)
        ax.set_xticks(np.arange(-180, 181, 45))
        ax.set_ylim(-30, np.ceil(10 * np.log10(g_tot.max())) + 2)
        ax.grid(True, alpha=0.4)
    axes[0].set_ylabel('Gain (dB)')
    axes[0].legend(loc='lower center', fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'pattern.png'), dpi=150)

    # ---------- summary --------------------------------------------------------------
    summary['parameters'] = dict(PATCH_L=PATCH_L, CORNER_CUT=CORNER_CUT,
                                 CUT_DIAGONAL=CUT_DIAGONAL, FEED_OFFSET=FEED_OFFSET,
                                 SUB_EPS_R=SUB_EPS_R, SUB_TAN_D=SUB_TAN_D, SUB_H=SUB_H,
                                 SUB_SIZE=SUB_SIZE, USE_COPPER_LOSS=USE_COPPER_LOSS)
    with open(os.path.join(out_dir, 'summary.json'), 'w') as fh:
        json.dump(summary, fh, indent=2)

    print('\n==================== CP patch summary ====================')
    for k, v in summary.items():
        if k != 'parameters':
            print('%-32s %s' % (k, v))
    print('Plots and data written to', out_dir)
    return summary


# =============================================================================
# 5 · Main
# =============================================================================
def main(mode=RUN_MODE):
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(SIM_PATH, exist_ok=True)

    fdtd, csx, mesh, port, nf2ff = build_model()
    plot_geometry(mesh, OUT_DIR)

    # The 3-D viewer needs AppCSXCAD (not built on this Mac yet). The XML can be
    # opened later with it: AppCSXCAD ~/openEMS_sims/cp_patch_24ghz/cp_patch.xml
    csx.Write2XML(os.path.join(SIM_PATH, 'cp_patch.xml'))

    if mode == 'preview':
        print('Preview only: see', os.path.join(OUT_DIR, 'geometry_mesh.png'))
        plt.show()
        return None

    if mode == 'full':
        fdtd.Run(SIM_PATH, cleanup=True, verbose=1)

    summary = post_process(port, nf2ff, OUT_DIR)
    plt.show()
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Single CP patch @ 24 GHz (openEMS)')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--preview', action='store_true', help='geometry + mesh only')
    group.add_argument('--postproc', action='store_true', help='skip FDTD, re-plot')
    args, _ = parser.parse_known_args()   # tolerate extra args injected by IDEs
    if args.preview:
        main('preview')
    elif args.postproc:
        main('postproc')
    else:
        main(RUN_MODE)
