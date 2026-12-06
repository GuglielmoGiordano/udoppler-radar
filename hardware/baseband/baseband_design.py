# -*- coding: utf-8 -*-
"""I/Q baseband of the radar board: component values and frequency response.

    python hardware/baseband/baseband_design.py

One channel (I and Q are identical), from the BGT24 IF output to the STM32 ADC pin:

    IF (1 kohm source) --+-- C_CW --+-- [NC] switch (TS5A23157) COM -- stage 1 (+17 dB)
                         |          R_CW to VREF       |
                         +-- C_A --+-- C_B --+-- [NO]  |  MODE_SEL high = FMCW (NO)
                                   R_A       R_B       |
                                  to VREF   to VREF    v
    stage 1: non-inverting, G = 1 + (R_F || C_F) / R_G      (ADA4807-2 half B)
    stage 2: multiple-feedback low-pass, G = -R2/R1, 2nd order (ADA4807-2 half A)
    ADC:     R_ADC + C_ADC (kick-back filter of the sampling capacitor)

FMCW path: 2nd-order high-pass (two RC sections) at 33 kHz, the beat of a 10 m target
(D-10). CW path: 1st-order AC coupling at ~20 Hz. Gain 34 dB, low-pass 900 kHz (D-11).
Everything is biased at VREF = VDDA / 2 (buffered), the centre of the ADC range.
Values are rounded to E12 (C) / E24 (R) and the response is recomputed with them.
"""
from pathlib import Path
import numpy as np
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'results' / 'hardware' / 'baseband'

RS = 1.0e3            # BGT24 IF output impedance (datasheet: 1 kohm max)
C_IN = 20e-12         # switch (on) + op-amp input capacitance at the selected node
F_HPF, F_CW, F_LPF, G_DB = 33e3, 20.0, 900e3, 34.0

E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3,
       4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]


def eround(v, series):
    d = 10 ** np.floor(np.log10(v))
    return min((s * d for s in series + [10.0]), key=lambda x: abs(np.log(x / v)))


def par(*z):
    return 1 / sum(1 / x for x in z)


def response(f, p, mode):
    """Complex gain IF (open-circuit source voltage) -> ADC pin."""
    s = 2j * np.pi * f
    zc = lambda c: 1 / (s * c)
    # input networks, solved as a ladder (VREF = AC ground)
    # FM ladder: node A (R_A to gnd), C_B, node B (R_B || C_IN if selected)
    zb = par(p['R_B'], zc(C_IN)) if mode == 'FMCW' else p['R_B']
    za = par(p['R_A'], zc(p['C_B']) + zb)
    z_fm = zc(p['C_A']) + za
    if mode == 'FMCW':
        z_cw_load = zc(p['C_CW']) + p['R_CW']
        zload = par(z_fm, z_cw_load)
        v_if = zload / (RS + zload)                 # at the IF pin
        v_a = v_if * za / z_fm
        v_in = v_a * zb / (zc(p['C_B']) + zb)
    else:
        zcw_node = par(p['R_CW'], zc(C_IN))
        z_cw = zc(p['C_CW']) + zcw_node
        zload = par(z_fm, z_cw)
        v_if = zload / (RS + zload)
        v_in = v_if * zcw_node / z_cw
    zf = par(p['R_F'], zc(p['C_F']))
    g1 = 1 + zf / p['R_G']
    r1, r2, r3, c1, c2 = p['R1'], p['R2'], p['R3'], p['C1'], p['C2']
    g2 = -(1 / (r1 * r3 * c1 * c2)) / (s ** 2 + s / c1 * (1 / r1 + 1 / r2 + 1 / r3)
                                     + 1 / (r2 * r3 * c1 * c2))
    g3 = 1 / (1 + s * p['R_ADC'] * p['C_ADC'])
    return v_in * g1 * g2 * g3


def mfb(r1, r2, f0, q, c2):
    """R3, C1 of the MFB low-pass for given R1, R2, C2, f0, Q."""
    w0 = 2 * np.pi * f0

    def err(r3):
        c1 = 1 / (w0 ** 2 * r2 * r3 * c2)
        return (1 / c1) * (1 / r1 + 1 / r2 + 1 / r3) - w0 / q
    r3 = brentq(err, 1.0, 1e7)
    return r3, 1 / (w0 ** 2 * r2 * r3 * c2)


def corner(p, mode, lo=True):
    """-3 dB frequency below (lo) or above the passband."""
    f = np.logspace(0, 8, 4000)
    g = np.abs(response(f, p, mode))
    ref = g[np.argmin(np.abs(f - (200e3 if mode == 'FMCW' else 5e3)))]
    idx = np.where(g >= ref / np.sqrt(2))[0]
    return f[idx[0]] if lo else f[idx[-1]]


def design():
    p = dict(R_CW=eround(1 / (2 * np.pi * F_CW * 470e-9) - RS, E24), C_CW=470e-9,
             R_A=4.7e3, R_B=47e3, C_B=150e-12, C_A=1.5e-9,
             R_G=1.0e3, R_F=6.2e3, C_F=10e-12,
             R1=1.0e3, R2=6.8e3, C2=10e-12, R_ADC=47.0, C_ADC=470e-12)
    p['R3'], p['C1'] = mfb(p['R1'], p['R2'], 1.2e6, 0.75, p['C2'])   # provisional
    # high-pass: scale both capacitors together until the FMCW corner is 33 kHz
    k = brentq(lambda k: corner({**p, 'C_A': p['C_A'] * k, 'C_B': p['C_B'] * k}, 'FMCW')
               - F_HPF, 0.05, 20)
    p['C_A'], p['C_B'] = eround(p['C_A'] * k, E12), eround(p['C_B'] * k, E12)
    # low-pass: stage-1 pole at 2.5 MHz, MFB Q 0.75, tune f0 for -3 dB at 900 kHz
    p['C_F'] = eround(1 / (2 * np.pi * 2.5e6 * p['R_F']), E12)

    def lpf_err(f0):
        r3, c1 = mfb(p['R1'], p['R2'], f0, 0.75, p['C2'])
        return corner({**p, 'R3': r3, 'C1': c1}, 'FMCW', lo=False) - F_LPF
    f0 = brentq(lpf_err, 0.5e6, 2.5e6)
    r3, c1 = mfb(p['R1'], p['R2'], f0, 0.75, p['C2'])
    p['R3'], p['C1'] = eround(r3, E24), eround(c1, E12)
    # stage-1 feedback resistor: 34 dB total at 200 kHz in FMCW mode

    def g_err(rf):
        q = {**p, 'R_F': rf}
        return 20 * np.log10(abs(response(np.array([2e5]), q, 'FMCW')[0])) - G_DB
    p['R_F'] = eround(brentq(g_err, 2e3, 30e3), E24)
    p['C_F'] = eround(1 / (2 * np.pi * 2.5e6 * p['R_F']), E12)
    return p, f0


def fmt(v, unit):
    for div, pre in ((1e-12, 'p'), (1e-9, 'n'), (1e-6, 'µ'), (1, ''), (1e3, 'k')):
        if unit == 'F' and v < div * 1000 and div < 1:
            return '%g %s%s' % (round(v / div, 3), pre, unit)
        if unit == 'Ω' and v < div * 1000 and div >= 1:
            return '%g %s%s' % (round(v / div, 3), pre, unit)
    return '%g %s' % (v, unit)


def main():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    p, f0 = design()
    OUT.mkdir(parents=True, exist_ok=True)
    f = np.logspace(0, 7.3, 2000)
    lines = []
    for k_ in sorted(p):
        lines.append('%-6s %s' % (k_, fmt(p[k_], 'F' if k_.startswith('C') else 'Ω')))
    g_fm = 20 * np.log10(np.abs(response(f, p, 'FMCW')))
    g_cw = 20 * np.log10(np.abs(response(f, p, 'CW')))
    summ = ['FMCW: gain %.1f dB at 200 kHz, -3 dB %.1f kHz ... %.0f kHz'
            % (np.interp(2e5, f, g_fm), corner(p, 'FMCW') / 1e3, corner(p, 'FMCW', False) / 1e3),
            'CW:   gain %.1f dB at 5 kHz,   -3 dB %.1f Hz ... %.0f kHz'
            % (np.interp(5e3, f, g_cw), corner(p, 'CW'), corner(p, 'CW', False) / 1e3),
            'FMCW rejection of the 170 Hz leakage beat: %.0f dB'
            % (np.interp(2e5, f, g_fm) - np.interp(170, f, g_fm)),
            'MFB design f0 %.0f kHz, Q 0.75' % (f0 / 1e3)]
    (OUT / 'baseband_values.txt').write_text('\n'.join(lines + [''] + summ) + '\n')
    print('\n'.join(lines + [''] + summ))
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.semilogx(f, g_fm, color='#2a6fbb', lw=2, label='FMCW path (MODE_SEL = 1)')
    ax.semilogx(f, g_cw, color='#c8742a', lw=2, label='CW path (MODE_SEL = 0)')
    for x, t in ((170, 'leakage beat\n170 Hz'), (33e3, '10 m\n33 kHz'), (800e3, '240 m\n800 kHz')):
        ax.axvline(x, color='0.6', lw=0.8, ls='--')
        ax.text(x * 1.08, -55, t, fontsize=8, color='0.35')
    ax.set_xlim(1, 2e7)
    ax.set_ylim(-80, 40)
    ax.set_xlabel('Frequency (Hz)')
    ax.set_ylabel('Gain IF → ADC (dB)')
    ax.set_title('I/Q baseband, E-series values (one channel)')
    ax.grid(True, which='both', alpha=0.25)
    ax.legend(loc='lower center', fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / 'baseband_response.png', dpi=160)


if __name__ == '__main__':
    main()
