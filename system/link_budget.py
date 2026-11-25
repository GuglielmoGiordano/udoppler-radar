"""Radar link budget: from 'detect a DJI-class drone at 100-200 m' to antenna gain.

Computes, with the numbers in ``params.py``:

1. the dB ladder of the radar equation at the threshold and objective range,
2. detection margin vs range for the drone BODY (FMCW mode) and the ROTORS (CW mode),
3. the receive-antenna gain REQUIRED to detect the body at a given range, for several RCS,
4. the maximum detection range of each candidate Rx aperture.

Outputs (results/system/):
    link_budget_margin.png     margin over the detection threshold vs range
    required_rx_gain.png       Rx gain needed vs range, with candidate arrays overlaid
    link_budget_table.md       the dB ladder + range table, pasted into docs/link_budget.md

Usage (from the repo root):  python system/link_budget.py
"""

from __future__ import annotations

import math
import os

import numpy as np

import params as P

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "results", "system")

# Palette: fixed categorical order (blue, orange, aqua, yellow), neutral inks for limits
C_BLUE, C_ORANGE, C_AQUA, C_YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK_2, GRID = "#1f1f1f", "#5c5c5c", "#e7e7e7"


# ---------------------------------------------------------------------------
# Detection theory
# ---------------------------------------------------------------------------
def albersheim_db(pd: float, pfa: float, n: int = 1) -> float:
    """Required single-sample SNR (dB) for a non-fluctuating target, n samples
    integrated non-coherently (Albersheim 1981, accurate to ~0.2 dB)."""
    a = math.log(0.62 / pfa)
    b = math.log(pd / (1 - pd))
    return (-5 * math.log10(n)
            + (6.2 + 4.54 / math.sqrt(n + 0.44)) * math.log10(a + 0.12 * a * b + 1.7 * b))


# ---------------------------------------------------------------------------
# Radar equation
# ---------------------------------------------------------------------------
def ladder(r_m: float, rcs_dbsm: float, gt_dbi: float, gr_dbi: float,
           pt_dbm: float = P.PT_DBM_TYP, nf_db: float | None = None):
    """Return the radar-equation terms (dB) giving C/N0 in dB-Hz, as an ordered list."""
    if nf_db is None:
        nf_db = P.NF_SSB_DB + P.NF_BASEBAND_PENALTY_DB
    lam = P.LAMBDA0
    terms = [
        ("Tx power P_t (BGT24LTR11 typ)", pt_dbm - 30),
        ("Tx back-off (EIRP limit)", -P.TX_BACKOFF_DB),
        ("Tx antenna gain G_t", gt_dbi),
        ("Rx antenna gain G_r", gr_dbi),
        ("lambda^2", 10 * math.log10(lam ** 2)),
        ("target RCS sigma", rcs_dbsm),
        ("(4 pi)^3", -30 * math.log10(4 * math.pi)),
        ("R^4", -40 * math.log10(r_m)),
        ("atmosphere (two-way)", -2 * P.ATM_DB_PER_KM * r_m / 1e3),
        ("polarisation loss", -P.L_POL_DB),
        ("processing loss (window, straddle)", -P.L_PROC_DB),
        ("1 / kT0", -10 * math.log10(P.K_B * P.T0)),
        ("receiver noise figure", -nf_db),
    ]
    return terms


def cn0_dbhz(*args, **kw) -> float:
    return sum(v for _, v in ladder(*args, **kw))


def gains():
    gt = P.realized_gain_dbi(*P.TX_ARRAY)
    gr = P.realized_gain_dbi(*P.RX_ARRAY)
    gr_up = P.realized_gain_dbi(*P.RX_ARRAY_UPGRADE)
    return gt, gr, gr_up


def body_snr_cpi_db(r, gr_dbi, rcs_dbsm=P.RCS_BODY_DBSM):
    gt = P.realized_gain_dbi(*P.TX_ARRAY)
    return cn0_dbhz(r, rcs_dbsm, gt, gr_dbi) + 10 * math.log10(P.T_CPI)


# required SNR per CPI for Pd/Pfa with N_CPI_NONCOH CPIs integrated non-coherently
SNR_REQ_BODY = albersheim_db(P.PD, P.PFA, P.N_CPI_NONCOH)

# Rotor / micro-Doppler: energy spread over the full blade Doppler band B_md, read in an
# STFT of window T_W averaged over T_OBS (feature-level detection, looser Pfa).
T_W = 4e-3
T_OBS = 4 * P.T_CW_DWELL                      # 4 frames of CW dwell ~ 0.5 s
B_MD = 2 * (2 * P.ROTOR_TIP_SPEED / P.LAMBDA0)   # two-sided blade Doppler band
N_AVG = int(T_OBS / T_W)
SNR_REQ_ROTOR = albersheim_db(0.9, 1e-3, N_AVG)


NF_CW = P.NF_SSB_DB + P.NF_BASEBAND_PENALTY_DB + P.FLICKER_PENALTY_CW_DB


def rotor_snr_cell_db(r, gr_dbi, rotor_rel_db=P.ROTOR_REL_DB):
    """Pessimistic 'spread' model: time-averaged rotor RCS, energy spread uniformly over
    the whole blade Doppler band B_md. SNR per STFT cell."""
    gt = P.realized_gain_dbi(*P.TX_ARRAY)
    return (cn0_dbhz(r, P.RCS_BODY_DBSM + rotor_rel_db, gt, gr_dbi, nf_db=NF_CW)
            - 10 * math.log10(B_MD))


# Optimistic 'blade-flash' model: each blade gives a short specular flash when it is
# perpendicular to the line of sight (twice per revolution). Flash duration = time the
# blade spends inside its own specular lobe (~0.886*lambda/(2L) rad).
OMEGA = 2 * math.pi * P.ROTOR_RATE_HZ
TAU_FLASH = 0.886 * P.LAMBDA0 / (2 * P.BLADE_LEN) / OMEGA
FLASH_RATE = 2 * P.N_BLADES * P.ROTOR_RATE_HZ * P.N_ROTORS
N_FLASH = min(8000, int(FLASH_RATE * T_OBS))
SNR_REQ_FLASH = albersheim_db(0.9, 1e-3, N_FLASH)


def flash_snr_db(r, gr_dbi, peak_rel_db=P.FLASH_PEAK_REL_DB):
    """Energy-to-noise ratio E/N0 of ONE blade flash (matched to its duration)."""
    gt = P.realized_gain_dbi(*P.TX_ARRAY)
    return (cn0_dbhz(r, P.RCS_BODY_DBSM + peak_rel_db, gt, gr_dbi, nf_db=NF_CW)
            + 10 * math.log10(TAU_FLASH))


def max_range(fun_margin, lo=1.0, hi=2000.0) -> float:
    """Range where margin(r) crosses 0 dB (margin is monotone decreasing in r)."""
    if fun_margin(lo) < 0:
        return float("nan")
    if fun_margin(hi) > 0:
        return hi
    for _ in range(80):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if fun_margin(mid) > 0 else (lo, mid)
    return lo


def required_gr_dbi(r, rcs_dbsm):
    """Rx gain that gives exactly SNR_REQ_BODY at range r (Tx and everything else fixed)."""
    return SNR_REQ_BODY - body_snr_cpi_db(r, 0.0, rcs_dbsm)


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


def plot_margin(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    gt, gr, gr_up = gains()
    r = np.geomspace(10, 400, 400)
    fig, ax = plt.subplots(figsize=(8.5, 5), dpi=150)
    _style(ax)
    ax.axvspan(P.R_DETECT_THRESHOLD, P.R_DETECT_OBJECTIVE, color="#f0f0f0", zorder=0)
    ax.text(141, -38, "mission 100-200 m", ha="center", va="bottom", color=INK_2, fontsize=8)
    ax.axhline(0, color=INK, lw=1)
    ax.text(10.5, 0.8, "detection threshold (P$_d$ 0.9)", color=INK, fontsize=8)

    curves = [
        ("Body, Tx 4x4 / Rx 4x4 (baseline)", C_BLUE, "-",
         lambda x: body_snr_cpi_db(x, gr) - SNR_REQ_BODY),
        ("Body, Rx 8x8 (upgrade path)", C_ORANGE, "-",
         lambda x: body_snr_cpi_db(x, gr_up) - SNR_REQ_BODY),
        ("Rotors, 4x4/4x4, CW: blade-flash model", C_AQUA, "-",
         lambda x: flash_snr_db(x, gr) - SNR_REQ_FLASH),
        ("Rotors, 4x4/4x4, CW: spread model", C_AQUA, "--",
         lambda x: rotor_snr_cell_db(x, gr) - SNR_REQ_ROTOR),
    ]
    offsets = [(4, 6), (4, -14), (-36, 6), (4, -14)]
    for (label, col, ls, f), off in zip(curves, offsets):
        m = np.array([f(x) for x in r])
        ax.plot(r, m, color=col, lw=2, ls=ls, label=label)
        rmax = max_range(f)
        ax.plot([rmax], [0], "o", ms=7, color=col, mec="white", mew=2, zorder=5)
        ax.annotate(f"{rmax:.0f} m", (rmax, 0), xytext=off, textcoords="offset points",
                    color=INK, fontsize=8)
    # rotor uncertainty: everything between the two rotor models
    lo = np.array([rotor_snr_cell_db(x, gr) - SNR_REQ_ROTOR for x in r])
    hi = np.array([flash_snr_db(x, gr) - SNR_REQ_FLASH for x in r])
    ax.fill_between(r, lo, hi, color=C_AQUA, alpha=0.12, lw=0,
                    label="Rotor model uncertainty (to be measured)")

    ax.set_xscale("log")
    ax.set_xticks([10, 20, 50, 100, 200, 400])
    ax.set_xticklabels(["10", "20", "50", "100", "200", "400"])
    ax.set_xlim(10, 400)
    ax.set_ylim(-40, 40)
    ax.set_xlabel("Range (m)", color=INK)
    ax.set_ylabel("Margin over required SNR (dB)", color=INK)
    ax.set_title(f"Link margin, DJI-class drone (body σ = {P.RCS_BODY_DBSM:.0f} dBsm), "
                 f"EIRP {P.PT_DBM_TYP - P.TX_BACKOFF_DB + gt:.1f} dBm", color=INK, fontsize=10, loc="left")
    ax.legend(loc="lower left", fontsize=8, frameon=True, facecolor="white", edgecolor="none")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def plot_required_gain(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    r = np.linspace(50, 300, 300)
    fig, ax = plt.subplots(figsize=(8.5, 5), dpi=150)
    _style(ax)
    ax.axvspan(P.R_DETECT_THRESHOLD, P.R_DETECT_OBJECTIVE, color="#f0f0f0", zorder=0)
    rcs_set = [(-25.0, C_YELLOW), (-20.0, C_BLUE), (-15.0, C_ORANGE), (-10.0, C_AQUA)]
    for rcs, col in rcs_set:
        g = [required_gr_dbi(x, rcs) for x in r]
        lw = 2.6 if rcs == P.RCS_BODY_DBSM else 1.6
        ax.plot(r, g, color=col, lw=lw,
                label=f"σ = {rcs:.0f} dBsm ({10 ** (rcs / 10):.3g} m²)")
    for name in ("4x4", "8x8", "16x16"):
        g = P.realized_gain_dbi(*P.ANTENNA_OPTIONS[name])
        ax.axhline(g, color=INK_2, lw=0.9, ls="--")
        side = P.ANTENNA_OPTIONS[name][0] * P.ELEMENT_SPACING * 1e3
        ax.text(298, g + 0.4, f"{name} Rx: {g:.1f} dBi, {side:.0f} mm, "
                f"HPBW {P.array_hpbw_deg(P.ANTENNA_OPTIONS[name][0]):.0f}°",
                ha="right", va="bottom", color=INK_2, fontsize=8)
    ax.set_xlim(50, 300)
    ax.set_ylim(5, 40)
    ax.set_xlabel("Required detection range (m)", color=INK)
    ax.set_ylabel("Required Rx realized gain (dBi)", color=INK)
    ax.set_title("Rx antenna gain needed to detect the body (Tx 4x4, EIRP held at the 20 dBm limit)",
                 color=INK, fontsize=10, loc="left")
    ax.legend(loc="upper left", fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------
def table_md() -> str:
    gt, gr, gr_up = gains()
    lines = []
    lines.append("### Radar-equation ladder (body, FMCW mode, Tx 4x4 / Rx 4x4)\n")
    lines.append(f"| Term | @ {P.R_DETECT_THRESHOLD:.0f} m (dB) | @ {P.R_DETECT_OBJECTIVE:.0f} m (dB) |")
    lines.append("|---|---:|---:|")
    l1 = ladder(P.R_DETECT_THRESHOLD, P.RCS_BODY_DBSM, gt, gr)
    l2 = ladder(P.R_DETECT_OBJECTIVE, P.RCS_BODY_DBSM, gt, gr)
    for (k, v1), (_, v2) in zip(l1, l2):
        lines.append(f"| {k} | {v1:+.1f} | {v2:+.1f} |")
    c1, c2 = sum(v for _, v in l1), sum(v for _, v in l2)
    lines.append(f"| **C/N0 (dB-Hz)** | **{c1:.1f}** | **{c2:.1f}** |")
    ti = 10 * math.log10(P.T_CPI)
    lines.append(f"| coherent integration T_CPI = {P.T_CPI*1e3:.0f} ms | {ti:+.1f} | {ti:+.1f} |")
    lines.append(f"| **SNR per CPI (dB)** | **{c1 + ti:.1f}** | **{c2 + ti:.1f}** |")
    lines.append(f"| required SNR per CPI (Pd {P.PD}, Pfa {P.PFA:g}, {P.N_CPI_NONCOH} CPIs non-coh.) "
                 f"| {SNR_REQ_BODY:.1f} | {SNR_REQ_BODY:.1f} |")
    lines.append(f"| **margin (dB)** | **{c1 + ti - SNR_REQ_BODY:+.1f}** | **{c2 + ti - SNR_REQ_BODY:+.1f}** |")
    lines.append("")
    lines.append("### Maximum range vs receive aperture (Tx 4x4, EIRP "
                 f"{P.PT_DBM_TYP - P.TX_BACKOFF_DB + gt:.1f} dBm typ)\n")
    lines.append("| Rx array | size (mm) | realized gain (dBi) | HPBW (°) | body σ=-20 dBsm | body σ=-15 dBsm | rotors, spread model | rotors, blade-flash model |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for name in ("2x2", "4x4", "8x8", "16x16"):
        nx, ny = P.ANTENNA_OPTIONS[name]
        g = P.realized_gain_dbi(nx, ny)
        rb = max_range(lambda x: body_snr_cpi_db(x, g) - SNR_REQ_BODY)
        rb15 = max_range(lambda x: body_snr_cpi_db(x, g, -15) - SNR_REQ_BODY)
        rr = max_range(lambda x: rotor_snr_cell_db(x, g) - SNR_REQ_ROTOR)
        rf = max_range(lambda x: flash_snr_db(x, g) - SNR_REQ_FLASH)
        lines.append(f"| {name} | {nx*P.ELEMENT_SPACING*1e3:.0f} | {g:.1f} | "
                     f"{P.array_hpbw_deg(nx):.0f} | {rb:.0f} m | {rb15:.0f} m | {rr:.0f} m | {rf:.0f} m |")
    lines.append("")
    lines.append(f"Required SNR: body {SNR_REQ_BODY:.1f} dB per CPI; rotors (spread) "
                 f"{SNR_REQ_ROTOR:.1f} dB per STFT cell ({N_AVG} spectra averaged, "
                 f"B_md = {B_MD/1e3:.1f} kHz); rotors (flash) {SNR_REQ_FLASH:.1f} dB E/N0 per flash "
                 f"({N_FLASH} flashes of {TAU_FLASH*1e6:.0f} µs in {T_OBS:.2f} s). "
                 f"CW-mode noise figure {NF_CW:.0f} dB (includes {P.FLICKER_PENALTY_CW_DB:.0f} dB flicker penalty).")
    return "\n".join(lines)


def main():
    os.makedirs(OUT, exist_ok=True)
    gt, gr, gr_up = gains()
    print(f"lambda0 = {P.LAMBDA0*1e3:.2f} mm, element spacing {P.ELEMENT_SPACING*1e3:.2f} mm")
    bo = P.TX_BACKOFF_DB
    print(f"Gt (4x4) = {gt:.1f} dBi, back-off {bo} dB -> EIRP typ {P.PT_DBM_TYP-bo+gt:.1f} dBm, "
          f"worst case {P.PT_DBM_MAX-bo+gt:.1f} dBm (limit {P.EIRP_MAX_DBM:.0f} dBm)")
    print(f"Gr 4x4 = {gr:.1f} dBi, 8x8 upgrade = {gr_up:.1f} dBi")
    print(f"Required SNR body (Albersheim, N={P.N_CPI_NONCOH}) = {SNR_REQ_BODY:.1f} dB; "
          f"single CPI = {albersheim_db(P.PD, P.PFA, 1):.1f} dB")
    plot_margin(os.path.join(OUT, "link_budget_margin.png"))
    plot_required_gain(os.path.join(OUT, "required_rx_gain.png"))
    md = table_md()
    with open(os.path.join(OUT, "link_budget_table.md"), "w") as fh:
        fh.write("<!-- generated by system/link_budget.py, do not edit by hand -->\n\n" + md + "\n")
    print(md)


if __name__ == "__main__":
    main()
