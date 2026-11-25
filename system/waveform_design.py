"""Waveform, timing, ADC, USB and baseband sizing, derived from the requirements.

Answers, with numbers from ``params.py``:

* why one fast-chirp FMCW waveform cannot do both range AND rotor micro-Doppler here
  (data-rate / ADC wall) -> two interleaved modes: FMCW (range) + CW (micro-Doppler);
* the chirp: bandwidth, ramp time, slope, beat frequency, PRF, unambiguous velocity;
* the frame: CPIs, CW dwell, update rate;
* ADC rate and USB throughput per mode -> USB full-speed is not enough -> high-speed;
* baseband filter corners and gain, Tx-Rx isolation needed to keep the LNA linear.

Outputs (results/system/):
    waveform_design_space.png   ramp time vs ADC rate / data rate / unambiguous velocity
    frame_timing.png            one 250 ms frame: 4 FMCW CPIs + CW dwell
    baseband_response.png       switched HPF + LPF vs beat frequency (= range)
    waveform_table.md           derived numbers, pasted into docs/requirements_flowdown.md

Usage (from the repo root):  python system/waveform_design.py
"""

from __future__ import annotations

import math
import os

import numpy as np

import params as P

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "results", "system")

C_BLUE, C_ORANGE, C_AQUA, C_YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK_2, GRID = "#1f1f1f", "#5c5c5c", "#e7e7e7"


def _style(ax):
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#c2c2c2")
    ax.tick_params(colors=INK_2)


# ---------------------------------------------------------------------------
# Derived numbers
# ---------------------------------------------------------------------------
def derive():
    d = {}
    lam = P.LAMBDA0
    d["lambda_mm"] = lam * 1e3
    d["dR_m"] = P.C0 / (2 * P.B_SWEEP)
    d["slope_Hz_s"] = P.B_SWEEP / P.T_RAMP
    d["fb_per_m_Hz"] = 2 * d["slope_Hz_s"] / P.C0
    d["fb_max_Hz"] = d["fb_per_m_Hz"] * P.R_MAX_INSTR
    d["T_ramp_us"] = P.T_RAMP * 1e6
    d["T_chirp_us"] = (P.T_RAMP + P.T_RESET) * 1e6
    d["PRF_Hz"] = 1 / (P.T_RAMP + P.T_RESET)
    d["samples_per_chirp"] = int(round(P.FS_ADC * P.T_RAMP))
    d["v_unamb_fmcw"] = lam * d["PRF_Hz"] / 4             # +/- (complex slow time)
    d["fD_vmax_Hz"] = 2 * P.V_RADIAL_MAX / lam
    d["rd_coupling_m"] = d["fD_vmax_Hz"] / d["fb_per_m_Hz"]
    d["chirps_per_cpi"] = int(round(P.T_CPI * d["PRF_Hz"]))
    d["dv_m_s"] = lam / (2 * P.T_CPI)
    d["migration_m"] = P.V_RADIAL_MAX * P.T_CPI
    d["f_tip_max_Hz"] = 2 * P.V_TIP_MAX / lam
    d["fs_cw_needed"] = 2 * d["f_tip_max_Hz"]               # complex: span = fs
    d["v_unamb_cw"] = lam * P.FS_CW / 4
    d["decim"] = int(P.FS_ADC / P.FS_CW)
    d["T_fmcw_ms"] = P.N_CPI_NONCOH * P.T_CPI * 1e3
    d["T_frame_ms"] = d["T_fmcw_ms"] + P.T_CW_DWELL * 1e3
    d["update_Hz"] = 1e3 / d["T_frame_ms"]
    bits = 2 * P.ADC_BITS_STORED                            # I + Q per complex sample
    duty = P.T_RAMP / (P.T_RAMP + P.T_RESET)
    d["rate_fmcw_bps"] = P.FS_ADC * bits * duty
    d["rate_cw_bps"] = P.FS_CW * bits
    d["rate_avg_bps"] = (d["rate_fmcw_bps"] * d["T_fmcw_ms"]
                         + d["rate_cw_bps"] * P.T_CW_DWELL * 1e3) / d["T_frame_ms"]
    # what a single fast-chirp waveform doing micro-Doppler would need
    prf_md = d["fs_cw_needed"]
    t_ramp_md = 1 / prf_md - P.T_RESET if 1 / prf_md > P.T_RESET else 0.8 / prf_md
    t_ramp_md = 0.8 / prf_md
    fb_md = 2 * P.B_SWEEP / t_ramp_md / P.C0 * P.R_MAX_INSTR
    d["fastchirp_PRF"] = prf_md
    d["fastchirp_Tramp_us"] = t_ramp_md * 1e6
    d["fastchirp_fs"] = fb_md / P.BEAT_FRACTION
    d["fastchirp_rate_bps"] = d["fastchirp_fs"] * bits * 0.8
    # baseband noise and gain
    nf = P.NF_SSB_DB + P.NF_BASEBAND_PENALTY_DB
    en_rf = math.sqrt(P.K_B * P.T0 * 10 ** (nf / 10) * 50)      # V/sqrt(Hz) at 50 ohm
    en_if = en_rf * 10 ** (P.CONV_GAIN_DB / 20)
    d["en_if_nV"] = en_if * 1e9
    v_noise_adc = en_if * 10 ** (P.G_BB_DB / 20) * math.sqrt(P.FS_ADC / 2)
    lsb = P.ADC_VFS / 2 ** P.ADC_BITS
    q_noise = lsb / math.sqrt(12)
    d["v_noise_adc_mV"] = v_noise_adc * 1e3
    d["q_noise_mV"] = q_noise * 1e3
    d["noise_over_q_dB"] = 20 * math.log10(v_noise_adc / q_noise)
    d["G_bb_min_dB"] = 20 * math.log10(2 * q_noise / (en_if * math.sqrt(P.FS_ADC / 2)))
    # Tx-Rx isolation so that leakage stays below IP1dB - backoff
    p_leak_max = P.IP1DB_DBM - P.IP1DB_BACKOFF_DB
    d["iso_req_typ_dB"] = P.PT_DBM_TYP - P.TX_BACKOFF_DB - p_leak_max
    d["iso_req_max_dB"] = P.PT_DBM_MAX - P.TX_BACKOFF_DB - p_leak_max
    d["fb_leak_Hz"] = d["fb_per_m_Hz"] * P.TX_RX_LEAK_PATH / 2  # path is one-way length
    hpf = lambda f, fc, n: (f / fc) ** n / math.sqrt(1 + (f / fc) ** (2 * n))
    d["leak_atten_dB"] = -20 * math.log10(hpf(d["fb_leak_Hz"], P.HPF_FMCW_HZ, 2))
    return d


def table_md(d) -> str:
    gb = lambda x: f"{x/1e6:.1f} Mbit/s"
    rows = [
        ("Wavelength λ", f"{d['lambda_mm']:.2f} mm", "f_c = 24.15 GHz"),
        ("Sweep bandwidth B", f"{P.B_SWEEP/1e6:.0f} MHz", "whole legal band 24.05-24.25 GHz [REG]"),
        ("Range bin ΔR = c/2B", f"{d['dR_m']:.2f} m", "R-3 (≤ 1 m)"),
        ("Instrumented range R_max", f"{P.R_MAX_INSTR:.0f} m", "> 200 m objective (R-2)"),
        ("Complex ADC rate f_s (per I/Q channel)", f"{P.FS_ADC/1e6:.1f} MS/s", "≤ ADC max, ≤ USB-HS"),
        ("Max beat f_b,max = 0.4 f_s", f"{d['fb_max_Hz']/1e3:.0f} kHz", "anti-alias guard"),
        ("Ramp time T_ramp = 2 R_max B / (c f_b,max)", f"{d['T_ramp_us']:.0f} µs", ""),
        ("Chirp slope S", f"{d['slope_Hz_s']/1e12:.2f} MHz/µs", "within ADF4159 ramp capability"),
        ("Beat per metre 2S/c", f"{d['fb_per_m_Hz']/1e3:.2f} kHz/m", ""),
        ("Samples per chirp", f"{d['samples_per_chirp']}", "→ range FFT 1024"),
        ("Chirp period (ramp + reset)", f"{d['T_chirp_us']:.0f} µs", "reset = PLL fly-back [ASSUMP]"),
        ("PRF", f"{d['PRF_Hz']/1e3:.1f} kHz", ""),
        ("Unambiguous velocity (FMCW)", f"±{d['v_unamb_fmcw']:.1f} m/s",
         f"< ±{P.V_RADIAL_MAX:.0f} m/s → resolved by CW mode"),
        ("Range-Doppler coupling at v_max", f"{d['rd_coupling_m']:.2f} m",
         "≈ 1 bin, corrected with CW Doppler"),
        ("CPI / chirps per CPI", f"{P.T_CPI*1e3:.0f} ms / {d['chirps_per_cpi']}", "link budget"),
        ("Velocity resolution λ/2T_CPI", f"{d['dv_m_s']:.2f} m/s", ""),
        ("Range migration in one CPI at v_max", f"{d['migration_m']:.2f} m", "< 1 bin ✓"),
        ("Max blade-tip Doppler 2 v_tip/λ", f"±{d['f_tip_max_Hz']/1e3:.1f} kHz", "R-5"),
        ("CW complex rate needed / chosen", f"{d['fs_cw_needed']/1e3:.1f} / {P.FS_CW/1e3:.0f} kS/s",
         f"decimate 2 MS/s by {d['decim']}"),
        ("Frame: FMCW + CW dwell", f"{d['T_fmcw_ms']:.0f} + {P.T_CW_DWELL*1e3:.0f} ms", ""),
        ("Update rate", f"{d['update_Hz']:.1f} Hz", "R-6 (≥ 4 Hz)"),
        ("Data rate FMCW / CW / average", f"{gb(d['rate_fmcw_bps'])} / {gb(d['rate_cw_bps'])} / "
         f"{gb(d['rate_avg_bps'])}", f"USB-FS ≈ {gb(P.USB_FS_PRACTICAL_BPS)} → needs USB-HS"),
        ("Fast-chirp alternative (micro-Doppler in FMCW)",
         f"PRF {d['fastchirp_PRF']/1e3:.0f} kHz, f_s {d['fastchirp_fs']/1e6:.0f} MS/s, "
         f"{gb(d['fastchirp_rate_bps'])}", "rejected: beyond MCU ADC and USB"),
        ("IF noise density (after mixer)", f"{d['en_if_nV']:.1f} nV/√Hz", "NF + conversion gain [DS]"),
        ("Baseband gain needed (noise ≥ 2× ADC q-noise)", f"≥ {d['G_bb_min_dB']:.0f} dB",
         f"chosen {P.G_BB_DB:.0f} dB"),
        ("Thermal / quantisation noise at ADC", f"{d['v_noise_adc_mV']:.2f} / {d['q_noise_mV']:.2f} mV rms",
         f"{d['noise_over_q_dB']:+.1f} dB"),
        ("Tx-Rx isolation needed (leak ≤ IP1dB − 10 dB)",
         f"≥ {d['iso_req_typ_dB']:.0f} dB (typ P_t), {d['iso_req_max_dB']:.0f} dB (max P_t)",
         "antenna requirement A-4"),
        ("Leakage beat / HPF rejection (FMCW)",
         f"{d['fb_leak_Hz']:.0f} Hz / {d['leak_atten_dB']:.0f} dB", "2nd-order HPF @ 33 kHz"),
    ]
    out = ["| Quantity | Value | Note / trace |", "|---|---:|---|"]
    out += [f"| {a} | {b} | {c} |" for a, b, c in rows]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Plots
# ---------------------------------------------------------------------------
def plot_design_space(d, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = np.geomspace(20e-6, 5e-3, 400)                      # ramp time
    fs_req = (2 * P.B_SWEEP / t / P.C0 * P.R_MAX_INSTR) / P.BEAT_FRACTION
    rate = fs_req * 2 * P.ADC_BITS_STORED * t / (t + P.T_RESET)
    v_un = P.LAMBDA0 / (t + P.T_RESET) / 4

    fig, (a1, a2) = plt.subplots(2, 1, sharex=True, figsize=(8.5, 7), dpi=150,
                                 gridspec_kw={"height_ratios": [1.4, 1]})
    for a in (a1, a2):
        _style(a)
        a.axvline(P.T_RAMP * 1e6, color=C_BLUE, lw=1, ls=":")
    a1.plot(t * 1e6, rate / 1e6, color=C_BLUE, lw=2, label="raw I/Q data rate during FMCW")
    for y, lab in [(P.USB_FS_PRACTICAL_BPS / 1e6, "USB 2.0 full-speed (practical)"),
                   (P.USB_HS_PRACTICAL_BPS / 1e6, "USB 2.0 high-speed (practical)")]:
        a1.axhline(y, color=INK_2, lw=0.9, ls="--")
        a1.text(4800, y * 1.12, lab, ha="right", color=INK_2, fontsize=8)
    # ADC conversion-rate walls, expressed as the data rate they would produce
    for name, fsmax in P.ADC_MAX_RATE.items():
        t_min = 2 * P.B_SWEEP * P.R_MAX_INSTR / (P.C0 * P.BEAT_FRACTION * fsmax)
        a1.axvspan(20, t_min * 1e6, color="#f0f0f0", zorder=0) if name == "STM32F723" else None
    t_f723 = 2 * P.B_SWEEP * P.R_MAX_INSTR / (P.C0 * P.BEAT_FRACTION * P.ADC_MAX_RATE["STM32F723"])
    a1.text(22, 0.5, f"ADC too slow\n(< {t_f723*1e6:.0f} µs needs\n> 2.4 MS/s)", color=INK_2,
            fontsize=8, va="bottom")
    a1.plot([P.T_RAMP * 1e6], [d["rate_fmcw_bps"] / 1e6], "o", ms=8, color=C_BLUE,
            mec="white", mew=2, zorder=5)
    a1.annotate(f"chosen: {P.T_RAMP*1e6:.0f} µs ramp, {P.FS_ADC/1e6:.0f} MS/s,\n"
                f"{d['rate_fmcw_bps']/1e6:.0f} Mbit/s",
                (P.T_RAMP * 1e6, d["rate_fmcw_bps"] / 1e6), xytext=(10, 10),
                textcoords="offset points", fontsize=8, color=INK)
    a1.set_yscale("log")
    a1.set_ylim(0.3, 3000)
    a1.set_ylabel("Data rate (Mbit/s)", color=INK)
    a1.set_title(f"FMCW ramp-time trade, B = {P.B_SWEEP/1e6:.0f} MHz, R_max = "
                 f"{P.R_MAX_INSTR:.0f} m", color=INK, fontsize=10, loc="left")
    a1.legend(loc="upper right", fontsize=8, frameon=False)

    a2.plot(t * 1e6, v_un, color=C_ORANGE, lw=2, label="unambiguous radial velocity (±)")
    a2.axhline(P.V_RADIAL_MAX, color=INK_2, lw=0.9, ls="--")
    a2.text(130, P.V_RADIAL_MAX * 1.1, f"R-4: drone up to {P.V_RADIAL_MAX:.0f} m/s",
            ha="left", color=INK_2, fontsize=8)
    a2.set_yscale("log")
    a2.set_ylabel("Velocity (m/s)", color=INK)
    a2.set_xscale("log")
    a2.set_xlabel("Ramp duration T_ramp (µs)", color=INK)
    a2.set_xlim(20, 5000)
    a2.text(25, 0.8, "Above the dashed line only if the ramp\nis < ~50 µs: impossible "
            "with this ADC.\nVelocity ambiguity is resolved by the CW mode.",
            fontsize=8, color=INK_2)
    a2.legend(loc="center right", fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def plot_frame(d, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 2.4), dpi=150)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=INK_2, left=False, labelleft=False)
    t0 = 0.0
    for k in range(P.N_CPI_NONCOH):
        w = P.T_CPI * 1e3
        ax.broken_barh([(t0 + 1, w - 2)], (1, 1), color=C_BLUE)
        ax.text(t0 + w / 2, 1.5, f"FMCW CPI {k+1}\n{d['chirps_per_cpi']} chirps", ha="center",
                va="center", color="white", fontsize=7.5)
        t0 += w
    w = P.T_CW_DWELL * 1e3
    ax.broken_barh([(t0 + 1, w - 2)], (1, 1), color=C_AQUA)
    ax.text(t0 + w / 2, 1.5, f"CW dwell, {P.FS_CW/1e3:.0f} kS/s I/Q\nmicro-Doppler",
            ha="center", va="center", color="white", fontsize=8)
    ax.annotate("", xy=(0, 0.6), xytext=(d["T_frame_ms"], 0.6),
                arrowprops=dict(arrowstyle="<->", color=INK_2))
    ax.text(d["T_frame_ms"] / 2, 0.35, f"frame {d['T_frame_ms']:.0f} ms → "
            f"{d['update_Hz']:.1f} Hz update", ha="center", color=INK, fontsize=8)
    ax.text(P.T_CPI * 1e3 / 2, 2.35,
            f"chirp = {d['T_ramp_us']:.0f} µs ramp + {P.T_RESET*1e6:.0f} µs reset, "
            f"PRF {d['PRF_Hz']/1e3:.0f} kHz", ha="left", color=INK_2, fontsize=8)
    ax.set_xlim(-2, d["T_frame_ms"] + 2)
    ax.set_ylim(0.1, 2.6)
    ax.set_xlabel("Time (ms)", color=INK)
    ax.set_title("One measurement frame", color=INK, fontsize=10, loc="left")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def plot_baseband(d, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    f = np.geomspace(10, 3e6, 600)

    def hpf(fc, n):
        x = (f / fc) ** n
        return x / np.sqrt(1 + x ** 2)

    lpf = 1 / np.sqrt(1 + (f / P.LPF_HZ) ** 8)               # 4th-order Butterworth-like
    h_fmcw = 20 * np.log10(hpf(P.HPF_FMCW_HZ, 2) * lpf) + P.G_BB_DB
    h_cw = 20 * np.log10(hpf(P.HPF_CW_HZ, 1) * lpf) + P.G_BB_DB

    fig, ax = plt.subplots(figsize=(8.5, 4.8), dpi=150)
    _style(ax)
    ax.plot(f, h_fmcw, color=C_BLUE, lw=2, label="FMCW path: 2nd-order HPF @ 33 kHz (R² compensation)")
    ax.plot(f, h_cw, color=C_AQUA, lw=2, label="CW path: AC coupling @ 20 Hz")
    ax.axvspan(200, d["f_tip_max_Hz"], color=C_AQUA, alpha=0.08, lw=0)
    ax.text(math.sqrt(200 * d["f_tip_max_Hz"]), -55, "CW micro-Doppler band", ha="center",
            color=INK_2, fontsize=8)
    marks = [(d["fb_leak_Hz"], "Tx→Rx leakage"), (d["fb_per_m_Hz"] * 10, "10 m"),
             (d["fb_per_m_Hz"] * 100, "100 m"), (d["fb_max_Hz"], f"{P.R_MAX_INSTR:.0f} m")]
    for fx, lab in marks:
        ax.axvline(fx, color=INK_2, lw=0.8, ls=":")
        ax.text(fx * 1.08, 48, lab, rotation=90, va="top", color=INK_2, fontsize=8)
    ax.set_xscale("log")
    ax.set_xlim(10, 3e6)
    ax.set_ylim(-80, 50)
    ax.set_xlabel("Baseband frequency (Hz)   [FMCW: beat frequency ∝ range]", color=INK)
    ax.set_ylabel("Gain (dB)", color=INK)
    ax.set_title("Switched baseband filter, one per I and Q channel", color=INK, fontsize=10,
                 loc="left")
    ax.legend(loc="lower right", fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def main():
    os.makedirs(OUT, exist_ok=True)
    d = derive()
    plot_design_space(d, os.path.join(OUT, "waveform_design_space.png"))
    plot_frame(d, os.path.join(OUT, "frame_timing.png"))
    plot_baseband(d, os.path.join(OUT, "baseband_response.png"))
    md = table_md(d)
    with open(os.path.join(OUT, "waveform_table.md"), "w") as fh:
        fh.write("<!-- generated by system/waveform_design.py, do not edit by hand -->\n\n" + md + "\n")
    print(md)


if __name__ == "__main__":
    main()
