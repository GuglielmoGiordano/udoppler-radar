"""Lower-loss implementations of the D-14 feed (corporate H-tree + 2x2 sequential rotation).

Same topology as option B of ``feed_tradestudy.py`` (sequential rotation is kept in
every case, so the axial-ratio result carries over); what changes is the line
technology, the laminate and where the feed sits in the stack-up:

    T0  baseline: microstrip on 0.168 mm RO4350B, feed on the patch layer
    T1  same, low-profile copper (Rq 1 um)
    T2  single layer, 0.254 mm RO4350B
    T3  single layer, 0.508 mm RO4350B
    T4  single layer, 0.254 mm RO3003 (PTFE/ceramic, Df 0.0010)
    T5  aperture-coupled: patches on 0.508 mm RO4350B, feed on 0.168 mm RO4350B behind the
        ground plane, chip on the back under the array centre
    T6  aperture-coupled: patches on 0.508 mm RO3003, feed on 0.254 mm RO3003
    T5a probe-fed: the tuned 0.168 mm patch fed by a via from a back-side feed
    T6a aperture-coupled: patches on a thin carrier suspended 0.6 mm over the ground (air)
    T7  aperture-coupled, SIW feed in 0.508 mm RO3003
    T8  suspended (air) stripline feed in a machined housing, probe/slot to the patches

For every option: feed loss (line + discontinuity radiation + launch/transitions),
patch radiation efficiency (conductor, dielectric, surface wave), element AR bandwidth,
realized gain, and a cost / manufacturability note.

Models (all stated, all to be replaced by openEMS): microstrip loss from mstrip.py;
SIW as a dielectric-filled TE10 guide; suspended stripline loss from literature;
discontinuity radiation scaled with (k0 h)^2 from the 0.168 mm allowance; patch losses
as Q factors calibrated to the openEMS patch (82 %); surface-wave efficiency from
Jackson's closed form.

Outputs: results/antenna/feed/low_loss_options.png and low_loss_table.md
Usage (repo root):  python antenna/feed/low_loss_options.py
"""
from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mstrip as ms                      # noqa: E402
import feed_tradestudy as ft             # noqa: E402

F0, D, L_PATCH = ft.F0, ft.D, ft.L_PATCH
K0 = 2 * np.pi * F0 / ms.C0 * 1e-3       # rad/mm
H_REF = 0.168                            # thickness of the openEMS patch / allowance reference
D_ARRAY = 18.72                          # dBi, directivity of the 4x4 (feed_tradestudy)
ETA_REF = ft.ETA_ELEM                    # 0.82, openEMS patch on 0.168 mm RO4350B
AR_BW_REF = 150e6                        # element AR < 3 dB width on 0.168 mm (openEMS)

LAMINATES = {   # name: (Dk, Df)   [DS] design Dk / Df at 10 GHz
    "RO4350B": (3.66, 0.0037),
    "RO3003": (3.00, 0.0010),
    "air": (1.0, 0.0),
}

L_LAUNCH = 0.20          # [ASSUMP] GCPW launch (all options)
L_SLOT = 0.15            # [ASSUMP] aperture coupling: back radiation of the slot (F/B ~ 15 dB)
L_VIA_TRANS = 0.10       # [ASSUMP] each extra layer/via transition (feed layer -> chip)
L_SIW_TRANS = 0.20       # [ASSUMP] microstrip -> SIW transition at the chip
AIR_CARRIER_ETA = 0.95   # [ASSUMP] air patch: loss in the thin carrier PCB and spacers
L_PROBE = 0.10           # [ASSUMP] via probe through the ground, per element
L_SSS_TRANS = 0.30       # [ASSUMP] PCB -> suspended stripline transition at the chip
SSS_DB_PER_MM = 0.005    # [ASSUMP] suspended stripline, 24 GHz, typical published values
DISC_SIW_DB = 0.05       # [ASSUMP] per SIW T / bend (no radiation, inductive-post tuning)

C_INK, C_INK2, C_GRID = ft.INK, ft.INK_2, ft.GRID


# ---------------------------------------------------------------------------
# Lines
# ---------------------------------------------------------------------------
def microstrip(lam, h, rq):
    er, td = LAMINATES[lam]
    out = {}
    for z in (35.4, 50.0, 85.0):
        w = ms.width(z, h, er)
        out[z] = dict(w=w, a=ms.alpha(w, h, er, F0, td, rq), lg=ms.lambda_g(w, h, er, F0))
    return out


def siw(lam, h, rq, fc_ratio=0.75):
    """Dielectric-filled TE10 guide of height h, cut-off at fc_ratio * F0."""
    er, td = LAMINATES[lam]
    fc = fc_ratio * F0
    k = 2 * np.pi * F0 * np.sqrt(er) / ms.C0            # rad/m
    beta = k * np.sqrt(1 - fc_ratio ** 2)
    a = ms.C0 / (2 * fc * np.sqrt(er))                  # m, equivalent width
    rs = np.sqrt(np.pi * F0 * ms.MU0 / ms.SIGMA_CU) * ms.roughness_groiss(F0, rq)
    eta = ms.ETA0 / np.sqrt(er)
    b = h * 1e-3
    ac = rs / (eta * b) * (1 + 2 * b / a * fc_ratio ** 2) / np.sqrt(1 - fc_ratio ** 2)
    ad = k ** 2 * td / (2 * beta)
    a_db = 8.686 * (ac + ad) * 1e-3
    lg = 2 * np.pi / beta * 1e3
    line = dict(w=a * 1e3, a=a_db, lg=lg)
    return {z: line for z in (35.4, 50.0, 85.0)}


def sss():
    line = dict(w=1.0, a=SSS_DB_PER_MM, lg=ms.C0 / F0 * 1e3)
    return {z: line for z in (35.4, 50.0, 85.0)}


# ---------------------------------------------------------------------------
# Paths (D-14 topology): front feed (same layer as patches) or back feed
# ---------------------------------------------------------------------------
def path_lengths(lines, back):
    """Mean line loss over the 16 elements, and the number of discontinuities per path."""
    q35, q85, lg = lines[35.4]["lg"] / 4, lines[85.0]["lg"] / 4, lines[50.0]["lg"]
    if back:   # chip on the back under the array centre; lines run under the patches to the slot
        trunk, last, stub = 3.0, D / 2, []
    else:      # H-tree fed at the centre from the array edge; edge-fed patches
        trunk, last, stub = 2 * D + 3.0, D / 2 - L_PATCH / 2, [(85.0, q85)]
    base = [(50.0, trunk - q35), (35.4, q35), (50.0, D - q35), (35.4, q35),
            (50.0, D - q35), (35.4, q35), (50.0, D / 2 - q35), (35.4, q35),
            (50.0, max(last - (q85 if stub else 0), 0.0))] + stub
    losses = []
    for k in ft.sr_index():
        segs = base + [(50.0, k * lg / 4)]
        losses.append(sum(lines[z]["a"] * l for z, l in segs))
    n_disc = dict(tee=4, bend=2 * 0.75, step=10 if not back else 8)
    return np.array(losses), n_disc, sum(l for _, l in base) + 1.5 * lg / 4


def disc_loss(n, h_line, kind):
    if kind == "siw":
        return (n["tee"] + n["bend"]) * DISC_SIW_DB
    if kind == "sss":
        return (n["tee"] + n["bend"]) * 0.01
    s = (h_line / H_REF) ** 2          # radiation from discontinuities ~ (k0 h)^2
    return s * (n["tee"] * ft.L_TEE_DB + n["bend"] * ft.L_BEND_DB + n["step"] * ft.L_STEP_DB)


# ---------------------------------------------------------------------------
# Patch element: efficiency and AR bandwidth vs substrate
# ---------------------------------------------------------------------------
def e_sw(h, er):
    """Jackson (1993) surface-wave efficiency of a horizontal dipole on a grounded slab."""
    n1 = np.sqrt(er)
    c1 = 1 - 1 / n1 ** 2 + 0.4 / n1 ** 4
    return 1 / (1 + 0.75 * np.pi * K0 * h / c1 * (1 - 1 / n1 ** 2) ** 3)


def q_rates(h, lam, rq):
    """1/Q of conductor and dielectric loss; Qc = h*sqrt(pi f mu sigma)/K_rough."""
    er, td = LAMINATES[lam]
    qc = h * 1e-3 * np.sqrt(np.pi * F0 * ms.MU0 * ms.SIGMA_CU) / ms.roughness_groiss(F0, rq)
    return 1 / qc, td


def _cal_qr():
    """Radiation 1/Q at the reference patch, from eta_cd = ETA_REF / e_sw."""
    ic, idl = q_rates(H_REF, "RO4350B", 2.8)
    eta_cd = ETA_REF / e_sw(H_REF, 3.66)
    return eta_cd / (1 - eta_cd) * (ic + idl)          # 1/Qr


IQR_REF = _cal_qr()


def patch(h, lam, rq):
    """(radiation efficiency, AR bandwidth in Hz). 1/Qr ~ h / sqrt(Dk) (thin-patch scaling)."""
    er = LAMINATES[lam][0]
    iqr = IQR_REF * (h / H_REF) * np.sqrt(3.66 / er)
    ic, idl = q_rates(h, lam, rq)
    eta = iqr / (iqr + ic + idl) * e_sw(h, er)
    if lam == "air":
        eta *= AIR_CARRIER_ETA
    ic0, id0 = q_rates(H_REF, "RO4350B", 2.8)
    ar_bw = AR_BW_REF * (iqr + ic + idl) / (IQR_REF + ic0 + id0)
    return eta, ar_bw


# ---------------------------------------------------------------------------
OPTIONS = [
    # key, label, feed lines, feed h, kind, back-fed, patch (lam, h, rq), extra losses, cost, fab note
    ("T0", "baseline: microstrip, 0.168 RO4350B, one layer", ("RO4350B", 0.168, 2.8), "ms", False,
     ("RO4350B", 0.168, 2.8), 0.0, 1.0, "2-layer RO4350B zone in FR4 hybrid; any RF fab"),
    ("T1", "same, low-profile copper", ("RO4350B", 0.168, 1.0), "ms", False,
     ("RO4350B", 0.168, 1.0), 0.0, 1.05, "LoPro foil option, same process"),
    ("T2", "one layer, 0.254 RO4350B", ("RO4350B", 0.254, 2.8), "ms", False,
     ("RO4350B", 0.254, 2.8), 0.0, 1.0, "same process; 50 ohm = 0.56 mm"),
    ("T3", "one layer, 0.508 RO4350B", ("RO4350B", 0.508, 2.8), "ms", False,
     ("RO4350B", 0.508, 2.8), 0.0, 1.0, "35 ohm stems 1.9 mm wide in 4.3 mm gaps; feed radiates"),
    ("T4", "one layer, 0.254 RO3003", ("RO3003", 0.254, 1.0), "ms", False,
     ("RO3003", 0.254, 1.0), 0.0, 1.6, "PTFE: special drilling/plating, fewer fabs, soft (dimensional tol.)"),
    ("T5a", "probe-fed: patch 0.168 RO4350B (tuned one), feed 0.168 RO4350B on the back",
     ("RO4350B", 0.168, 2.8), "ms", True, ("RO4350B", 0.168, 2.8), L_PROBE + L_VIA_TRANS, 1.8,
     "3-4 Cu layers, 2 RO4350B cores; 16 back-drilled or blind vias"),
    ("T5", "aperture-coupled: patch 0.508 RO4350B / feed 0.168 RO4350B", ("RO4350B", 0.168, 2.8), "ms",
     True, ("RO4350B", 0.508, 2.8), L_SLOT + L_VIA_TRANS, 2.0,
     "4 Cu layers, 2 Rogers cores + FR4; slot-to-patch registration"),
    ("T6", "aperture-coupled: patch 0.508 RO3003 / feed 0.254 RO3003", ("RO3003", 0.254, 1.0), "ms",
     True, ("RO3003", 0.508, 1.0), L_SLOT + L_VIA_TRANS, 3.0,
     "multilayer PTFE (bonding film), few prototype fabs"),
    ("T6a", "aperture-coupled: air-suspended patches (0.6 mm gap) / feed 0.168 RO4350B",
     ("RO4350B", 0.168, 2.8), "ms", True, ("air", 0.6, 2.8), L_SLOT + L_VIA_TRANS, 2.3,
     "second thin PCB for the patches on spacers; gap tolerance sets the resonance"),
    ("T7", "aperture-coupled, SIW feed in 0.508 RO3003", ("RO3003", 0.508, 1.0), "siw", True,
     ("RO3003", 0.508, 1.0), L_SLOT + L_SIW_TRANS, 3.2,
     "~600 vias; SIW 4.4 mm wide only fits behind the patches"),
    ("T8", "suspended stripline in a machined housing", ("air", 1.0, 1.0), "sss", True,
     ("RO4350B", 0.508, 2.8), L_SSS_TRANS + L_SLOT, 4.0,
     "CNC aluminium housing + thin carrier PCB; not a PCB-only build"),
]


def evaluate():
    rows = []
    for key, label, (lam, h, rq), kind, back, (plam, ph, prq), extra, cost, note in OPTIONS:
        lines = {"ms": lambda: microstrip(lam, h, rq), "siw": lambda: siw(lam, h, rq),
                 "sss": sss}[kind]()
        losses, nd, length = path_lengths(lines, back)
        line_db = -10 * np.log10(np.mean(10 ** (-losses / 10)))
        disc = disc_loss(nd, h, kind)
        feed = line_db + disc + L_LAUNCH + extra
        eta, ar_bw = patch(ph, plam, prq)
        g = D_ARRAY - feed + 10 * np.log10(eta)
        rows.append(dict(key=key, label=label, line=line_db, disc=disc, extra=L_LAUNCH + extra,
                         feed=feed, eta=eta, g=g, ar_bw=ar_bw, cost=cost, note=note,
                         a50=lines[50.0]["a"] * 10, w50=lines[50.0]["w"], length=length))
    return rows


def plot(rows, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(11, 5.4))
    y = np.arange(len(rows))[::-1]
    base = rows[0]["g"]
    parts = [("line", "line loss", ft.C_BLUE), ("disc", "discontinuity radiation", ft.C_YELLOW),
             ("extra", "launch / slot / transitions", ft.C_ORANGE)]
    for yi, r in zip(y, rows):
        x0 = 0.0
        for k, lab, c in parts:
            ax.barh(yi, r[k], left=x0, color=c, height=0.62, label=lab if yi == y[0] else None)
            x0 += r[k]
        pl = -10 * np.log10(r["eta"])
        ax.barh(yi, pl, left=x0, color=ft.C_AQUA, height=0.62,
                label="patch loss (Cu, dielectric, surface wave)" if yi == y[0] else None)
        x0 += pl
        ax.text(x0 + 0.05, yi, f"{r['g']:.1f} dBic  ({r['g'] - base:+.1f})", va="center",
                fontsize=8, color=C_INK)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{r['key']}  {r['label']}" for r in rows], fontsize=8)
    ax.set_xlabel("loss between chip pad and radiated co-pol field (dB)")
    ax.set_xlim(0, 4.6)
    fig.suptitle("Where the dB go between chip and beam, and realized gain of the 4x4 "
                 "(D-14 topology in every case)", color=C_INK, fontsize=10, x=0.01, ha="left")
    ft._style(ax)
    ax.grid(False, axis="y")
    ax.legend(frameon=False, fontsize=7.5, loc="upper center", bbox_to_anchor=(0.45, -0.13), ncol=4)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    rows = evaluate()
    os.makedirs(ft.OUT, exist_ok=True)
    plot(rows, os.path.join(ft.OUT, "low_loss_options.png"))
    t = ["<!-- generated by antenna/feed/low_loss_options.py, do not edit by hand -->", "",
         "| | option | 50 ohm line loss (dB/cm) | line (dB) | discontinuities (dB) | "
         "launch + slot + transitions (dB) | **feed loss (dB)** | patch efficiency | "
         "**realized gain (dBic)** | vs baseline (dB) | patch AR band (MHz) | board cost (x baseline) | "
         "fabrication |",
         "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        t.append(f"| {r['key']} | {r['label']} | {r['a50']:.2f} | {r['line']:.2f} | {r['disc']:.2f} | "
                 f"{r['extra']:.2f} | **{r['feed']:.2f}** | {r['eta'] * 100:.0f} % | **{r['g']:.1f}** | "
                 f"{r['g'] - rows[0]['g']:+.1f} | {r['ar_bw'] / 1e6:.0f} | {r['cost']:.1f} | {r['note']} |")
    t += ["", "All options keep the D-14 topology (corporate H-tree + 2x2 sequential rotation), so "
          "the array AR stays < 3 dB over the band in every case; the patch AR band is listed because "
          "a wider one also widens the gain-vs-tolerance window. Cost is a rough relative index of the "
          "bare RF board (not a quote)."]
    txt = "\n".join(t) + "\n"
    with open(os.path.join(ft.OUT, "low_loss_table.md"), "w") as fh:
        fh.write(txt)
    print(txt)


if __name__ == "__main__":
    main()
