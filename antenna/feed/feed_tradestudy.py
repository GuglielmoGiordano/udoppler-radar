"""Feed-network trade study for the 24 GHz 4x4 CP patch array.

Compares four ways to feed the 16 patches (docs/feed_network_tradestudy.md):

    A  corporate H-tree, all elements in the same orientation
    B  corporate H-tree with 2x2 sequential rotation (0/90/180/270 deg) in each quadrant
    C  hybrid: 1:4 corporate along the array edge + 4 end-fed series (comb) columns
    D  single end-fed series line through all 16 elements (serpentine)

on the numbers that decide it: feed loss on 0.168 mm RO4350B, realized gain, axial-ratio
bandwidth over 24.05-24.25 GHz (nominal and with fabrication tolerances), beam squint,
sidelobes / cross-pol, line length inside the aperture (spurious radiation) and minimum
line width (manufacturability).

Models are closed-form / array-factor level, deliberately simple and stated:
* microstrip loss: antenna/feed/mstrip.py (H&J + Bahl-Trivedi + Groiss roughness);
* element: corner-truncated patch as two orthogonal Lorentzian modes, Q fitted to the
  openEMS result of the tuned patch (AR < 3 dB 24.05-24.20 GHz, PR #1);
* element pattern cos^q(theta), q from the openEMS directivity (7.45 dBi), the same
  for both linear components (so the element's own AR does not change with angle);
* no mutual coupling. The openEMS array model (O-5) is what confirms or corrects this.

Outputs: results/antenna/feed/*.png and feed_tradestudy_table.md
Usage (repo root):  python antenna/feed/feed_tradestudy.py
"""
from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mstrip as ms  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "results", "antenna", "feed")

# ---------------------------------------------------------------------------
# Inputs  (tags as in system/params.py)
# ---------------------------------------------------------------------------
F_LOW, F_HIGH = 24.05e9, 24.25e9      # [REG] band (A-1)
F0 = 0.5 * (F_LOW + F_HIGH)           # array design frequency
LAM0 = ms.C0 / F0 * 1e3               # mm
D = 0.6 * LAM0                        # [CHOICE] element pitch, mm
N = 4                                 # 4 x 4

ER, TAND, H = 3.66, 0.0037, 0.168     # [DS] RO4350B design Dk, Df; 6.6 mil core
RQ_UM, T_CU = 2.8, 0.035              # [ASSUMP] std ED copper roughness; 1 oz finished
W_MIN = 0.10                          # [ASSUMP] mm, min track (prototype RF fabs ~0.1 mm)
ETCH_TOL = 0.020                      # [ASSUMP] mm, +- track / feature width tolerance
ER_TOL = 0.05                         # [DS] RO4350B Dk tolerance

# tuned single CP patch (openEMS, PR #1)
L_PATCH, CUT = 3.124, 0.30            # mm
F_AR_MIN = 24.125e9                   # AR minimum
AR_BAND = (24.05e9, 24.20e9)          # AR < 3 dB
D_ELEM_DBI, ETA_ELEM = 7.45, 0.82     # element directivity, radiation efficiency

# discontinuity radiation per path [ASSUMP], replaced by openEMS later
L_TEE_DB, L_BEND_DB, L_STEP_DB = 0.03, 0.02, 0.01
L_LAUNCH_DB = 0.20                    # [ASSUMP] GCPW launch + GCPW->MS transition (all options)

# Plot palette (same as system/ scripts)
C_BLUE, C_ORANGE, C_AQUA, C_YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK_2, GRID = "#1f1f1f", "#5c5c5c", "#e7e7e7"
OPT_COLOR = {"A": C_BLUE, "B": C_AQUA, "C": C_ORANGE, "D": C_YELLOW}
OPT_NAME = {
    "A": "A  corporate, same orientation",
    "B": "B  corporate + 2x2 sequential rotation",
    "C": "C  hybrid: 1:4 corporate + series columns",
    "D": "D  single series line (16)",
}


# ---------------------------------------------------------------------------
# 1. Lines on 0.168 mm RO4350B
# ---------------------------------------------------------------------------
def line(z):
    w = ms.width(z, H, ER)
    return dict(z=z, w=w, lg=ms.lambda_g(w, H, ER, F0),
                a=ms.alpha(w, H, ER, F0, TAND, RQ_UM, T_CU))


LINES = {z: line(z) for z in (35.4, 50.0, 70.7, 85.0, 100.0)}
LG50 = LINES[50.0]["lg"]
Q35, Q85 = LINES[35.4]["lg"] / 4, LINES[85.0]["lg"] / 4    # quarter-wave lengths


def seg_loss(segs):
    """segs: list of (Z, length_mm) -> dB."""
    return sum(LINES[z]["a"] * l for z, l in segs)


# ---------------------------------------------------------------------------
# 2. Topologies: path from the launch to every element
#    Design rule for all trees on this substrate: 50 ohm branches, the impedance step of
#    each T (2 x 50 -> 25 ohm) is matched by a 35.4 ohm lambda/4 on the T's stem (a 100 ohm
#    branch would be 0.09 mm wide, under W_MIN); each patch is matched by an 85 ohm
#    lambda/4 at its edge (Z_t of the edge-fed thread, PR #1).
# ---------------------------------------------------------------------------
def elem_xy():
    c = (np.arange(N) - (N - 1) / 2) * D
    X, Y = np.meshgrid(c, c, indexing="xy")
    return X.ravel(), Y.ravel()


def element_stub():
    """Last piece into the patch: 85 ohm lambda/4 (+ 50 ohm remainder)."""
    return [(85.0, Q85)]


def paths_a():
    return paths_corporate(a_flip() * LG50 / 2)


def paths_corporate(extra_delay_mm=None):
    """H-tree, trunk from below the array up the centre corridor (x = 0).

    Levels (from the array centre): +-d (x), +-d (y), +-d/2 (x), +-d/2 - L/2 (y, to the
    patch edge). Every T gets a 35.4 ohm lambda/4 on its stem.
    """
    trunk = 2 * D + 3.0
    last = D / 2 - L_PATCH / 2
    base = [(50.0, trunk - Q35), (35.4, Q35),          # T1 at array centre
            (50.0, D - Q35), (35.4, Q35),              # T2
            (50.0, D - Q35), (35.4, Q35),              # T3 at 2x2 cell centre
            (50.0, D / 2 - Q35), (35.4, Q35),          # T4
            (50.0, max(last - Q85, 0.0))] + element_stub()
    n_disc = dict(tee=4, bend=0, step=2 * 4 + 2)
    paths = []
    for k in range(N * N):
        p = list(base)
        nd = dict(n_disc)
        if extra_delay_mm is not None and extra_delay_mm[k] > 0:
            p.append((50.0, extra_delay_mm[k]))
            nd["bend"] += 2                              # one meander = 2 mitred bends
        paths.append((p, nd))
    return paths


def sr_index():
    """Step 0..3 of each element in its 2x2 cell, counted from bottom-left in the same
    sense as the element rotation (SR_SENSE), so that all four feeds face the cell centre
    (pinwheel). The same cell is repeated in the four quadrants."""
    order = ({(0, 0): 0, (1, 0): 1, (1, 1): 2, (0, 1): 3} if SR_SENSE > 0 else
             {(0, 0): 0, (0, 1): 1, (1, 1): 2, (1, 0): 3})
    return np.array([order[c] for c in cell_pos()])


def cell_pos():
    """(column, row) of each element inside its 2x2 cell."""
    X, Y = elem_xy()
    return [(int(np.round(x / D + 1.5)) % 2, int(np.round(y / D + 1.5)) % 2) for x, y in zip(X, Y)]


def a_flip():
    """Option A: the last T feeds the lower patch of a pair from its top edge and the upper
    patch from its bottom edge. For the 180-deg-symmetric truncated patch that is a 180 deg
    rotation, so the upper patch needs lambda_g/2 more line to stay in phase."""
    return np.array([r for _, r in cell_pos()], float)


def paths_sr():
    delays = sr_index() * LG50 / 4             # 0, lg/4, lg/2, 3lg/4
    return paths_corporate(delays), delays


def paths_hybrid():
    """1:4 corporate along the bottom edge, then 4 end-fed comb columns (pitch lambda_g)."""
    out = []
    for row in range(N):
        p = [(50.0, 3.0 - Q35), (35.4, Q35),                 # trunk to T1 (array bottom centre)
             (50.0, D - Q35), (35.4, Q35),                   # T2 at +-d
             (50.0, D / 2), (50.0, D / 2 + 1.0)]             # to column foot
        p += [(50.0, row * LG50)]                            # along the comb line
        p += element_stub()
        out.append((p, dict(tee=2 + row + 1, bend=1, step=2 * 2 + 2)))
    return [out[r] for r in range(N) for _ in range(N)]


def paths_series16():
    out = []
    for k in range(N * N):
        col_changes = k // N
        p = [(50.0, 3.0), (50.0, k * LG50 + col_changes * (D + LG50 / 2))] + element_stub()
        out.append((p, dict(tee=k + 1, bend=2 * col_changes, step=2)))
    return out


def feed_efficiency(paths):
    """Equal radiated power per element by design -> eta = mean(10^(-L_n/10))."""
    losses = np.array([seg_loss(p) + nd["tee"] * L_TEE_DB + nd["bend"] * L_BEND_DB
                       + nd["step"] * L_STEP_DB for p, nd in paths]) + L_LAUNCH_DB
    eta = np.mean(10 ** (-losses / 10))
    return -10 * np.log10(eta), losses


def unique_length(option):
    """Total feed metal length (mm) inside the aperture, a proxy for spurious radiation."""
    if option in ("A", "B"):
        tree = 2 * D + 2 * 2 * D + 4 * 2 * (D / 2) + 8 * 2 * (D / 2 - L_PATCH / 2)
        # B: lambda_g/2 on one T3 branch + lambda_g/4 on one branch of each T4, per cell
        extra = 8 * LG50 / 2 if option == "A" else 4 * (2 + 1 + 1) * LG50 / 4
        return tree + extra
    if option == "C":
        return 2 * D + 4 * D + 4 * (D / 2 + 1 + 3 * LG50) + 16 * Q85
    return 15 * LG50 + 3 * (D + LG50 / 2) + 16 * Q85


# ---------------------------------------------------------------------------
# 3. Element: corner-truncated patch as two orthogonal modes
# ---------------------------------------------------------------------------
def mode_fields(f, fc, q, split=1.0):
    """Local (Ex, Ey) of a single-feed CP patch. Modes at fc(1 -+ delta), delta = split/2Q:
    each mode is 45 deg off resonance at fc -> 90 deg between them, equal amplitudes."""
    delta = split / (2 * q)
    f1, f2 = fc * (1 - delta), fc * (1 + delta)
    ex = 1 / (1 + 1j * q * (f / f1 - f1 / f))
    ey = 1 / (1 + 1j * q * (f / f2 - f2 / f))
    return ex, ey


def circ(ex, ey):
    """(A_R, A_L) components for a wave along +z, e^{jwt} (IEEE): RHCP = (x - j y)/sqrt2."""
    return (ex + 1j * ey) / np.sqrt(2), (ex - 1j * ey) / np.sqrt(2)


def ar_db(a_co, a_x):
    r = np.abs(a_co) / np.maximum(np.abs(a_x), 1e-12)
    return 20 * np.log10(np.abs((r + 1) / np.maximum(np.abs(r - 1), 1e-12)))


def fit_q():
    """Q such that the element AR < 3 dB band is AR_BAND (bisection on its width)."""
    f = np.linspace(23.8e9, 24.5e9, 7001)

    def bw(q):
        ex, ey = mode_fields(f, F_AR_MIN, q)
        a, b = circ(ex, ey)
        ok = f[ar_db(a, b) < 3]
        return ok[-1] - ok[0]

    lo, hi = 5.0, 500.0
    target = AR_BAND[1] - AR_BAND[0]
    for _ in range(60):
        mid = np.sqrt(lo * hi)
        lo, hi = (mid, hi) if bw(mid) > target else (lo, mid)
    return np.sqrt(lo * hi)


Q_ELEM = fit_q()
Q_EXP = 10 ** (D_ELEM_DBI / 10) / 2 - 1          # cos^q power pattern, D = 2(q+1)


def _hand_and_sense():
    """Dominant hand of the element (0 = RHCP, 1 = LHCP) and the rotation sense whose
    phase advance cancels a lagging (longer-line) feed phase for that hand."""
    ex, ey = mode_fields(F_AR_MIN, F_AR_MIN, Q_ELEM)
    a0 = circ(ex, ey)
    hand = 0 if abs(a0[0]) > abs(a0[1]) else 1
    a90 = circ(*rot(ex, ey, np.pi / 2))[hand]
    return hand, int(np.sign(np.angle(a90 / a0[hand])))


def rot(ex, ey, psi):
    c, s = np.cos(psi), np.sin(psi)
    return c * ex - s * ey, s * ex + c * ey


HAND, SR_SENSE = _hand_and_sense()


# ---------------------------------------------------------------------------
# 4. Array: co/cross-pol fields
# ---------------------------------------------------------------------------
def array_config(option):
    """Per-element rotation psi_n and feed delay (rad at F0)."""
    if option == "B":
        k = sr_index()
        return SR_SENSE * k * np.pi / 2, k * np.pi / 2, HAND
    flip = a_flip()                                        # option A (C, D use A's model)
    return flip * np.pi, flip * np.pi, HAND


def array_fields(option, f, theta, phi, fc_scale=None, split=None, amp=None, phase=None):
    """Co/cross-pol (hand of the element) far-field sums. Vectorised over f (1-D) and
    angles (theta, phi same shape). fc_scale/split/amp/phase: per-element (n,) or
    per-board scalars for tolerance runs."""
    psi, lag, hand = array_config(option)
    X, Y = elem_xy()
    n = X.size
    fc = F_AR_MIN * (np.ones(n) if fc_scale is None else fc_scale * np.ones(n))
    sp = np.ones(n) if split is None else split * np.ones(n)
    am = np.ones(n) if amp is None else amp * np.ones(n)
    ph = np.zeros(n) if phase is None else phase * np.ones(n)
    f = np.atleast_1d(f)[:, None]                           # (F, 1)
    k0 = 2 * np.pi * f / ms.C0 * 1e-3                       # rad/mm
    th, ph_ = np.atleast_1d(theta).ravel(), np.atleast_1d(phi).ravel()
    u = np.sin(th) * np.cos(ph_)
    v = np.sin(th) * np.sin(ph_)
    g = np.cos(np.minimum(th, np.pi / 2)) ** (Q_EXP / 2)    # amplitude element pattern
    co = np.zeros((f.shape[0], th.size), complex)
    xp = np.zeros_like(co)
    for i in range(n):
        ex, ey = mode_fields(f[:, 0], fc[i], Q_ELEM, sp[i])
        ex, ey = rot(ex, ey, psi[i])
        a = circ(ex, ey)
        w = am[i] * np.exp(-1j * (lag[i] * f[:, 0] / F0 + ph[i]))
        sv = np.exp(1j * k0 * (X[i] * u + Y[i] * v))         # (F, A)
        co += (w * a[hand])[:, None] * sv
        xp += (w * a[1 - hand])[:, None] * sv
    return co * g, xp * g


def directivity_dbi(option, f=F0, nth=181, nph=72):
    th = np.linspace(0, np.pi / 2, nth)
    ph = np.linspace(0, 2 * np.pi, nph, endpoint=False)
    TH, PH = np.meshgrid(th, ph, indexing="ij")
    co, xp = array_fields(option, f, TH, PH)
    p = (np.abs(co) ** 2 + np.abs(xp) ** 2).reshape(nth, nph)
    integ = np.trapezoid(p.sum(axis=1) * (2 * np.pi / nph) * np.sin(th), th)
    p0co = np.abs(co.reshape(nth, nph)[0, 0]) ** 2
    return 10 * np.log10(4 * np.pi * p0co / integ)


def cut(option, f, phi, th_deg):
    th = np.radians(th_deg)
    co, xp = array_fields(option, f, th, np.full_like(th, phi))
    return co[0], xp[0]


def sidelobe_db(co):
    p = 20 * np.log10(np.abs(co) / np.abs(co).max() + 1e-15)
    i0 = np.argmax(p)
    # walk to first null on the right side
    j = i0
    while j + 1 < p.size and p[j + 1] < p[j]:
        j += 1
    return p[j:].max()


# ---------------------------------------------------------------------------
# 5. Tolerances (Monte Carlo)
# ---------------------------------------------------------------------------
def monte_carlo(option, n_boards=400, seed=1):
    """Max AR over 24.05-24.25 GHz within theta <= 10 deg, per simulated board.

    Per board (correlated, uniform): Dk +-ER_TOL, patch/cut etch +-ETCH_TOL.
    Per element (random, normal): patch size sigma 5 um, cut sigma 5 um,
    feed amplitude sigma 0.25 dB, feed phase sigma 3 deg.
    """
    rng = np.random.default_rng(seed)
    f = np.linspace(F_LOW, F_HIGH, 21)
    th = np.radians(np.array([0, 5, 10, 10, 10, 10]))
    ph = np.radians(np.array([0, 0, 0, 45, 90, 135]))
    n = N * N
    worst, gain_drop, pol = [], [], []
    for _ in range(n_boards):
        der = rng.uniform(-ER_TOL, ER_TOL)
        detch = rng.uniform(-ETCH_TOL, ETCH_TOL)             # on the patch side length
        dl = detch + rng.normal(0, 0.005, n)
        dcut = detch + rng.normal(0, 0.005, n)
        fc_scale = (L_PATCH / (L_PATCH + dl)) * (1 - 0.5 * 0.95 * der / ER)
        split = ((CUT + dcut) / CUT) ** 2
        amp = 10 ** (rng.normal(0, 0.25, n) / 20)
        pha = np.radians(rng.normal(0, 3.0, n))
        co, xp = array_fields(option, f, th, ph, fc_scale, split, amp, pha)
        worst.append(ar_db(co, xp).max())
        g = np.abs(co[:, 0]) ** 2
        gain_drop.append(10 * np.log10(g.min() / NOMINAL_G0[option]))
        pol.append(-10 * np.log10((g / (g + np.abs(xp[:, 0]) ** 2)).min()))
    return np.array(worst), np.array(gain_drop), np.array(pol)


NOMINAL_G0 = {}


# ---------------------------------------------------------------------------
# 6. Beam squint
# ---------------------------------------------------------------------------
def squint_deg(f, n_elem_line=4, pitch=D):
    """End-fed series line with lambda_g(F0) between taps; quasi-TEM, non-dispersive."""
    dphi = 2 * np.pi * (f / F0 - 1)                 # extra phase per element
    k0 = 2 * np.pi * f / ms.C0 * 1e-3
    return np.degrees(np.arcsin(np.clip(dphi / (k0 * pitch), -1, 1)))


# ---------------------------------------------------------------------------
# Plots
# ---------------------------------------------------------------------------
def _style(ax):
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#c2c2c2")
    ax.tick_params(colors=INK_2)


def plot_lines(path):
    import matplotlib.pyplot as plt
    z = np.linspace(30, 110, 161)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.8))
    for h, c in ((0.168, C_BLUE), (0.254, C_ORANGE), (0.508, C_AQUA)):
        w = np.array([ms.width(zz, h, ER) for zz in z])
        a = np.array([ms.alpha(ww, h, ER, F0, TAND, RQ_UM, T_CU) for ww in w])
        lab = f"h = {h:.3f} mm" + ("  (baseline)" if h == H else "")
        a1.plot(z, w, color=c, lw=2, label=lab)
        a2.plot(z, a * 10, color=c, lw=2, label=lab)       # dB/cm
    a1.axhline(W_MIN, color=INK_2, ls="--", lw=1)
    a1.text(31, W_MIN * 1.08, f"min track {W_MIN:.2f} mm", color=INK_2, fontsize=8)
    a1.set_yscale("log")
    a1.set_xlabel("Z0 (ohm)")
    a1.set_ylabel("track width (mm)")
    a1.set_title("Microstrip width on RO4350B", color=INK, fontsize=10, loc="left")
    a2.set_xlabel("Z0 (ohm)")
    a2.set_ylabel("loss at 24.15 GHz (dB/cm)")
    a2.set_ylim(0, 0.45)
    a2.set_title("Line loss (conductor with ED-copper roughness + dielectric)",
                 color=INK, fontsize=10, loc="left")
    for a in (a1, a2):
        _style(a)
        a.axvspan(35.4, 85, color=GRID, alpha=0.5, lw=0)
    a1.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_ar(path, mc):
    import matplotlib.pyplot as plt
    f = np.linspace(23.95e9, 24.35e9, 401)
    fig, ax = plt.subplots(figsize=(7.6, 4.0))
    ex, ey = mode_fields(f, F_AR_MIN, Q_ELEM)
    a, b = circ(ex, ey)
    ax.plot(f / 1e9, ar_db(a, b), color=INK_2, lw=1.4, ls=":", label="single patch (openEMS fit)")
    for o in ("A", "B"):
        co, xp = array_fields(o, f, np.array([0.0]), np.array([0.0]))
        ax.plot(f / 1e9, ar_db(co[:, 0], xp[:, 0]), color=OPT_COLOR[o], lw=2.2,
                label=OPT_NAME[o] + ", broadside")
        co, xp = array_fields(o, f, np.radians([10.0]), np.radians([45.0]))
        ax.plot(f / 1e9, ar_db(co[:, 0], xp[:, 0]), color=OPT_COLOR[o], lw=1.2, ls="--",
                label=OPT_NAME[o][:2] + "  at 10 deg off broadside (phi 45)")
    # a +1 % shifted board for A and B
    for o in ("A", "B"):
        co, xp = array_fields(o, f, np.array([0.0]), np.array([0.0]), fc_scale=0.99)
        ax.plot(f / 1e9, ar_db(co[:, 0], xp[:, 0]), color=OPT_COLOR[o], lw=1.0, alpha=0.55,
                label=OPT_NAME[o][:2] + "  board with Dk/etch shift (-1 % f_res)")
    ax.axvspan(F_LOW / 1e9, F_HIGH / 1e9, color=GRID, alpha=0.6, lw=0)
    ax.axhline(3, color=INK_2, lw=1, ls="--")
    ax.text(23.96, 3.2, "A-1: AR < 3 dB", color=INK_2, fontsize=8)
    ax.set_ylim(0, 12)
    ax.set_xlim(f[0] / 1e9, f[-1] / 1e9)
    ax.set_xlabel("frequency (GHz)")
    ax.set_ylabel("axial ratio (dB)")
    ax.set_title("Array axial ratio: same orientation vs 2x2 sequential rotation",
                 color=INK, fontsize=10, loc="left")
    _style(ax)
    ax.legend(frameon=False, fontsize=7, loc="upper center", ncol=1)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_patterns(path):
    import matplotlib.pyplot as plt
    th = np.linspace(-90, 90, 721)
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    for ax, o in zip(axs, ("A", "B")):
        ref = None
        for phi, ls in ((0.0, "-"), (np.pi / 4, "--")):
            co, xp = cut(o, F_HIGH, phi, th)
            ref = np.abs(co).max() if ref is None else ref
            ax.plot(th, 20 * np.log10(np.abs(co) / ref + 1e-9), color=OPT_COLOR[o], lw=2, ls=ls,
                    label=f"co-pol, phi = {np.degrees(phi):.0f} deg")
            ax.plot(th, 20 * np.log10(np.abs(xp) / ref + 1e-9), color=INK_2, lw=1.2, ls=ls,
                    label=f"cross-pol, phi = {np.degrees(phi):.0f} deg")
        ax.set_ylim(-45, 2)
        ax.set_xlim(-90, 90)
        ax.set_xlabel("theta (deg)")
        ax.set_title(OPT_NAME[o] + "  @ 24.25 GHz", color=INK, fontsize=9.5, loc="left")
        _style(ax)
    axs[0].set_ylabel("normalised gain (dB)")
    h, lab = axs[1].get_legend_handles_labels()
    fig.legend([(hh) for hh in h], lab, frameon=False, fontsize=8, loc="lower center", ncol=4)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_squint(path):
    import matplotlib.pyplot as plt
    f = np.linspace(F_LOW, F_HIGH, 101)
    hp = np.degrees(0.886 * LAM0 / (N * D))
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.plot(f / 1e9, squint_deg(f), color=OPT_COLOR["C"], lw=2,
            label="C  end-fed series column (4 elements)")
    ax.plot(f / 1e9, squint_deg(f), color=OPT_COLOR["D"], lw=1.2, ls="--",
            label="D  serpentine (same step per element)")
    ax.plot(f / 1e9, 0 * f, color=OPT_COLOR["A"], lw=2, label="A / B  corporate (equal paths)")
    ax.axhspan(-hp / 2, hp / 2, color=GRID, alpha=0.6, lw=0)
    ax.text(24.06, hp / 2 - 1.5, f"half-power beam +-{hp / 2:.1f} deg", color=INK_2, fontsize=8)
    ax.set_ylim(-hp / 2 - 1, hp / 2 + 1)
    ax.set_xlabel("frequency (GHz)")
    ax.set_ylabel("beam direction (deg)")
    ax.set_title("Beam squint over the band", color=INK, fontsize=10, loc="left")
    _style(ax)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_yield(path, mc):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    bins = np.linspace(0, 15, 61)
    for o in ("A", "B"):
        ax.hist(np.clip(mc[o][0], 0, 15), bins=bins, color=OPT_COLOR[o], alpha=0.75,
                label=f"{OPT_NAME[o]}: yield {np.mean(mc[o][0] < 3) * 100:.0f} %")
    ax.axvline(3, color=INK_2, ls="--", lw=1)
    ax.set_xlabel("worst AR over 24.05-24.25 GHz, theta <= 10 deg (dB)")
    ax.set_ylabel("boards")
    ax.set_title("Fabrication tolerance: Dk +-0.05, etch +-20 um, feed errors",
                 color=INK, fontsize=10, loc="left")
    _style(ax)
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_layout(path):
    """Schematic top view of A, B and C (centre-lines; not a layout)."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon
    X, Y = elem_xy()
    fig, axs = plt.subplots(1, 3, figsize=(12, 4.4))

    def patch(ax, x, y, psi, feed_dir=None, color=INK):
        """feed_dir: angle (rad) of the fed edge; a short stub marks it."""
        a, c = L_PATCH / 2, CUT * 2.2                      # exaggerate the cut to show it
        pts = np.array([(-a + c, -a), (a, -a), (a, a - c), (a - c, a), (-a, a), (-a, -a + c)])
        R = np.array([[np.cos(psi), -np.sin(psi)], [np.sin(psi), np.cos(psi)]])
        pts = pts @ R.T + (x, y)
        ax.add_patch(Polygon(pts, closed=True, fc="#f6d27a", ec="#b7861a", lw=0.8))
        if feed_dir is not None:
            u = np.array([np.cos(feed_dir), np.sin(feed_dir)])
            p0, p1 = np.array([x, y]) + a * u, np.array([x, y]) + (a + 0.9) * u
            ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color=color, lw=1.6)

    def ln(ax, pts, z=50.0, color=C_BLUE):
        pts = np.array(pts)
        ax.plot(pts[:, 0], pts[:, 1], color=color, lw=1.0 + 4 * LINES[z]["w"],
                solid_capstyle="butt")

    # A: H-tree, B: same tree to the cell centres + SR boxes
    for ax, o in zip(axs[:2], ("A", "B")):
        psi, _, _ = array_config(o)
        base = np.pi / 2 if (o == "A" or SR_SENSE < 0) else 0.0
        for x, y, p in zip(X, Y, psi):
            patch(ax, x, y, p, base + p if o == "B" else None)
        col = OPT_COLOR[o]
        ln(ax, [(0, -2 * D - 3), (0, 0)], color=col)
        ln(ax, [(-D, 0), (D, 0)], color=col)
        for sx in (-1, 1):
            ln(ax, [(sx * D, -D), (sx * D, D)], color=col)
            for sy in (-1, 1):
                if o == "A":
                    ln(ax, [(sx * D - D / 2, sy * D), (sx * D + D / 2, sy * D)], color=col)
                    for ex in (-1, 1):
                        x0 = sx * D + ex * D / 2
                        ln(ax, [(x0, sy * D - (D / 2 - L_PATCH / 2)),
                                (x0, sy * D + (D / 2 - L_PATCH / 2))], color=col)
                else:
                    ax.add_patch(Polygon(
                        np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)]) * (D / 2 - L_PATCH / 2)
                        + (sx * D, sy * D), closed=True, fc="white", ec=col, lw=1.2))
                    ax.text(sx * D, sy * D, "0/90\n180/270", ha="center", va="center",
                            fontsize=5.5, color=col, zorder=5,
                            bbox=dict(fc="white", ec="none", pad=0.5))
        ax.set_title(OPT_NAME[o], color=INK, fontsize=9.5, loc="left")

    # C: corporate along the bottom + comb columns
    ax = axs[2]
    for x, y in zip(X, Y):
        patch(ax, x, y, 0.0)
    col = OPT_COLOR["C"]
    yb = -2 * D - 1.0
    ln(ax, [(0, yb - 3), (0, yb)], color=col)
    ln(ax, [(-1.5 * D, yb), (1.5 * D, yb)], color=col)
    for x in np.unique(X):
        xl = x + L_PATCH / 2 + 0.9
        ln(ax, [(x, yb), (xl, yb), (xl, 1.5 * D)], color=col)
        for y in np.unique(Y):
            ln(ax, [(xl, y), (x + L_PATCH / 2, y)], z=85.0, color=col)
    ax.set_title(OPT_NAME["C"], color=INK, fontsize=9.5, loc="left")

    for ax in axs:
        ax.set_aspect("equal")
        ax.set_xlim(-2.4 * D, 2.4 * D)
        ax.set_ylim(-2.9 * D - 1, 2.3 * D)
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_visible(False)
    fig.text(0.01, 0.01, f"pitch {D:.2f} mm (0.6 lambda0), patch {L_PATCH} mm, line widths to "
             "scale x4. Schematic centre-lines, not a layout; patch rotation in B is the "
             "sequential-rotation angle, the stub marks the fed edge.", fontsize=7.5, color=INK_2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------------------
def main():
    import matplotlib
    matplotlib.use("Agg")
    os.makedirs(OUT, exist_ok=True)

    paths = {"A": paths_a(), "B": paths_sr()[0], "C": paths_hybrid(), "D": paths_series16()}
    feed = {o: feed_efficiency(p) for o, p in paths.items()}

    # nominal broadside co-pol power at the AR centre (reference for tolerance gain drop)
    for o in ("A", "B"):
        co, _ = array_fields(o, np.array([F0]), np.array([0.0]), np.array([0.0]))
        NOMINAL_G0[o] = np.abs(co[0, 0]) ** 2
    mc = {o: monte_carlo(o) for o in ("A", "B")}

    fband = np.linspace(F_LOW, F_HIGH, 201)
    rows = []
    for o in ("A", "B", "C", "D"):
        arr = o if o in ("A", "B") else "A"                 # C, D: same element orientation
        d_dbi = directivity_dbi(arr)
        co, xp = array_fields(arr, fband, np.array([0.0]), np.array([0.0]))
        ar_bs = ar_db(co[:, 0], xp[:, 0])
        co10, xp10 = array_fields(arr, fband, np.radians([10.0] * 3), np.radians([0, 45, 90.0]))
        ar10 = ar_db(co10, xp10).max(axis=1)
        good = fband[np.maximum(ar_bs, ar10) < 3]
        th = np.linspace(-90, 90, 1441)
        sll = max(sidelobe_db(cut(arr, F0, 0.0, th)[0]), sidelobe_db(cut(arr, F0, np.pi / 2, th)[0]))
        c45, x45 = cut(arr, F_HIGH, np.pi / 4, th)
        xpol = 20 * np.log10(np.abs(x45).max() / np.abs(c45).max())
        sq = np.abs(squint_deg(np.array([F_LOW, F_HIGH]))).max() if o in ("C", "D") else 0.0
        g = d_dbi - feed[o][0] - 10 * np.log10(1 / ETA_ELEM)
        src = o if o in mc else "A"
        rows.append(dict(
            o=o, loss=feed[o][0], spread=np.ptp(feed[o][1]), d=d_dbi, g=g,
            ar_ok=(good.min() / 1e9, good.max() / 1e9) if good.size else None,
            ar_max=max(ar_bs.max(), ar10.max()), sll=sll, xpol=xpol, sq=sq,
            yield_=np.mean(mc[src][0] < 3) * 100, ar_p90=np.percentile(mc[src][0], 90),
            length=unique_length(o)))

    plot_lines(os.path.join(OUT, "line_width_loss.png"))
    plot_ar(os.path.join(OUT, "axial_ratio.png"), mc)
    plot_patterns(os.path.join(OUT, "patterns_band_edge.png"))
    plot_squint(os.path.join(OUT, "beam_squint.png"))
    plot_yield(os.path.join(OUT, "tolerance_yield.png"), mc)
    plot_layout(os.path.join(OUT, "topologies.png"))

    # ---- tables -------------------------------------------------------------
    t = ["<!-- generated by antenna/feed/feed_tradestudy.py, do not edit by hand -->", "",
         "### Lines on RO4350B 0.168 mm at 24.15 GHz", "",
         "| Z0 (ohm) | width (mm) | lambda_g (mm) | loss (dB/cm) | buildable (>= %.2f mm) |" % W_MIN,
         "|---:|---:|---:|---:|---|"]
    for z, l in LINES.items():
        t.append(f"| {z:g} | {l['w']:.3f} | {l['lg']:.2f} | {10 * l['a']:.3f} | "
                 f"{'yes' if l['w'] >= W_MIN else '**no**'} |")
    t += ["", f"Element model: Q = {Q_ELEM:.1f} (fit to AR < 3 dB over 24.05-24.20 GHz), "
          f"cos^q pattern with q = {Q_EXP:.2f}; pitch {D:.3f} mm, lambda_g(50 ohm) = {LG50:.2f} mm.",
          "", "### Gain, loss, beam", "",
          "| Option | feed loss (dB) | loss spread over elements (dB) | directivity (dBi) | "
          "realized gain (dBic) | sidelobe level (dB) | squint at band edge (deg) | "
          "feed line inside the aperture (mm) |",
          "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        t.append(f"| {OPT_NAME[r['o']]} | {r['loss']:.2f} | {r['spread']:.2f} | {r['d']:.1f} | "
                 f"**{r['g']:.1f}** | {r['sll']:.1f} | {r['sq']:.1f} | {r['length']:.0f} |")
    t += ["", "Feed loss includes the GCPW launch (%.1f dB) and discontinuity allowances. Realized gain = "
          "directivity - feed loss - element radiation efficiency (%.0f %%, openEMS); mismatch not "
          "included." % (L_LAUNCH_DB, ETA_ELEM * 100),
          "", "### Polarisation (A-1: AR < 3 dB over 24.05-24.25 GHz)", "",
          "| Option | AR < 3 dB (broadside and 10 deg), GHz | worst AR in band (dB) | "
          "peak cross-pol, 24.25 GHz, phi 45 (dB) | yield AR < 3 dB with tolerances | "
          "AR, 90th percentile board (dB) | rotor-blade echo swing, 90th pct board, two-way (dB) | "
          "worst-orientation blade loss, 90th pct, two-way (dB) |",
          "|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        ar = "%.3f-%.3f" % r["ar_ok"] if r["ar_ok"] else "none"
        rho = (10 ** (r["ar_p90"] / 20) - 1) / (10 ** (r["ar_p90"] / 20) + 1)
        t.append(f"| {OPT_NAME[r['o']]} | {ar} | {r['ar_max']:.1f} | {r['xpol']:.1f} | "
                 f"**{r['yield_']:.0f} %** | {r['ar_p90']:.1f} | {2 * r['ar_p90']:.1f} | "
                 f"{-40 * np.log10(1 - rho):.1f} |")
    t += ["", f"Tolerance runs: {len(mc['A'][0])} boards per option, Dk +-{ER_TOL}, etch +-{ETCH_TOL * 1e3:.0f} um "
          "per board, plus per-element size, cut, amplitude and phase scatter; C and D share A's element "
          "orientation and therefore A's polarisation numbers. Blade swing = peak-to-peak echo change of a "
          "linear scatterer as it rotates (2 x AR in dB, Tx and Rx). The element resonance shift lowers the "
          f"broadside co-pol gain equally for all options: median {np.median(mc['A'][1]):.2f} dB, "
          f"10th percentile {np.percentile(mc['A'][1], 10):.2f} dB (worst frequency in band)."]
    txt = "\n".join(t) + "\n"
    with open(os.path.join(OUT, "feed_tradestudy_table.md"), "w") as fh:
        fh.write(txt)
    print(txt)


if __name__ == "__main__":
    main()
