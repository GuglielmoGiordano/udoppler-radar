# -*- coding: utf-8 -*-
"""Floorplan v0 of the full radar board (discussion sketch, not a KiCad layout).

Draws the board to scale with the *real* 4x4 ring-array geometry taken from
antenna/openems/patchsim (RingArray4x4, v2 parameters), so the sketch moves
with the antenna design. Everything that is not the antenna is a block with
its estimated footprint.

    python hardware/floorplan/draw_floorplan.py
    -> results/hardware/floorplan_v0.png

Orientation: top view, component side = antenna side (L1). The radar looks out
of the page (+z). Pin sides of the BGT24LTR11N16 follow the datasheet pin list
(1-5 west, 6-8 south, 9-13 east, 14-16 north, counter-clockwise from pin 1).
"""
from pathlib import Path
import sys

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'antenna' / 'openems'))
from patchsim.ring_array4x4 import RingArray4x4          # noqa: E402

# ---------------------------------------------------------------- parameters (mm)
LAM0 = 299.792458 / 24.125                  # free-space wavelength, 12.43 mm
ARRAY_PITCH = 40.0                          # Tx-centre to Rx-centre distance
EDGE_MARGIN = 5.2                           # ground margin array edge -> board edge (side)
TOP_MARGIN = 7.0                            # room for mounting holes above the arrays
LF_H = 24.0                                 # height of the low-frequency strip
CHIP = 2.5                                  # TSNP-16 body (check package drawing)

arr = RingArray4x4(L=3.108).build()         # v2 = full-wave run 2026-12-06
HALF = max(np.abs(np.r_[arr.patch_outline(c, r)]).max()   # patch extent half-width
           for _, c, r, _ in arr.elements)             # (12.8 mm)
IN_PT = np.asarray(arr.input_point)          # (-0.67, -13.80) in the array frame

W = ARRAY_PITCH + 2 * HALF + 2 * EDGE_MARGIN
Y_RF = 42.0                                 # y of array centres (= KiCad board)
H = 66.0                                    # board height (= KiCad board)
XC = W / 2
TX_C = np.array([XC + ARRAY_PITCH / 2, Y_RF])
RX_C = np.array([XC - ARRAY_PITCH / 2, Y_RF])


def tx_xf(p):
    """Array frame -> board, Tx: rotate -90 deg so the input faces the chip (west)."""
    p = np.atleast_2d(p)
    return np.c_[p[:, 1], -p[:, 0]] + TX_C


def rx_xf(p):
    """Rx = mirror image of Tx about the board centre line (opposite CP hand)."""
    q = tx_xf(p)
    return np.c_[2 * XC - q[:, 0], q[:, 1]]


TX_IN = tx_xf(IN_PT)[0]
RX_IN = rx_xf(IN_PT)[0]
CHIP_C = np.array([XC, TX_IN[1]])


def draw_array(ax, xf, label, hand):
    for n, c, r, _ in arr.elements:
        px, py = arr.patch_outline(c, r)
        q = xf(np.c_[px, py])
        ax.fill(q[:, 0], q[:, 1], color='#c8a24a', ec='#6b5317', lw=0.4, zorder=3)
    for s in arr.sections:
        q = xf(s.pts)
        ax.plot(q[:, 0], q[:, 1], color='#8a6a1c', lw=max(s.width * 2.2, 0.35),
                solid_capstyle='butt', zorder=3)
    c = xf(np.zeros(2))[0]
    ax.text(c[0], c[1] + HALF + 1.3, '%s 4×4 · %s' % (label, hand), ha='center',
            fontsize=8.5, weight='bold', zorder=6)


def block(ax, x, y, w, h, text, fc, fs=6.6):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=0.8',
                                fc=fc, ec='#333', lw=0.7, zorder=4))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center', fontsize=fs, zorder=5,
            linespacing=1.25)


def fence(ax, pts, pitch=1.0, **kw):
    pts = np.asarray(pts, float)
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(int(np.hypot(*(b - a)) / pitch), 1)
        t = np.linspace(0, 1, n + 1)
        q = a + np.outer(t, b - a)
        ax.plot(q[:, 0], q[:, 1], 'o', ms=1.3, color=kw.get('color', '#2c3e50'), zorder=4)


def main():
    fig = plt.figure(figsize=(15, 12.6))
    gs = fig.add_gridspec(2, 2, width_ratios=[2.05, 1], height_ratios=[1.05, 1],
                          wspace=0.12, hspace=0.22)
    gl = gs[:, 0].subgridspec(2, 1, height_ratios=[H + 8, LF_H + 12], hspace=0.08)
    ax = fig.add_subplot(gl[0])
    axb = fig.add_subplot(gl[1])
    axz = fig.add_subplot(gs[0, 1])
    axs = fig.add_subplot(gs[1, 1])

    # ---------------------------------------------------------- board + zones
    ax.add_patch(Rectangle((0, 0), W, H, fc='#1f5e3a', ec='k', lw=1.2, zorder=0))
    ax.add_patch(Rectangle((0, LF_H), W, H - LF_H, fc='#2f7d52', ec='none',
                           zorder=0.5))
    ax.text(6.0, H - 1.3, 'RF / ANTENNA ZONE', color='w', fontsize=7.5, va='top',
            zorder=6)
    # service corridor between the arrays: the only place where lines may cross the RF row
    ax.add_patch(Rectangle((RX_C[0] + HALF + 0.8, LF_H + 1.5),
                           ARRAY_PITCH - 2 * HALF - 1.6, H - LF_H - 2.3,
                           fc='none', ec='#f7f9f9', ls=(0, (2, 2)), lw=0.6, zorder=1))
    ax.text(XC, Y_RF + HALF - 0.5, 'service\ncorridor', color='#f7f9f9', fontsize=6.3,
            ha='center', va='top', zorder=6)
    ax.text(1.0, LF_H - 1.2, 'ANALOG STRIP  (PLL · TCXO · baseband)  —  digital is on the back (L4)',
            color='w', fontsize=7.5, va='top', zorder=6)

    draw_array(ax, rx_xf, 'Rx', 'RHCP (mirror)')
    draw_array(ax, tx_xf, 'Tx', 'LHCP')

    # ---------------------------------------------------------- chip + RF lines
    cx, cy = CHIP_C
    ax.add_patch(Rectangle((cx - CHIP / 2, cy - CHIP / 2), CHIP, CHIP, fc='#111', ec='w',
                           lw=0.6, zorder=5))
    ax.text(cx, cy + 2.7, 'BGT24LTR11', color='w', ha='center', fontsize=7, zorder=6,
            weight='bold')
    ax.plot([RX_IN[0], cx - CHIP / 2], [cy, cy], color='#f1c40f', lw=1.4, zorder=5)
    ax.plot([cx + CHIP / 2, TX_IN[0]], [cy, cy], color='#f1c40f', lw=1.4, zorder=5)
    ax.add_patch(Rectangle((cx + 3.0, cy - 0.35), 1.0, 0.7, fc='#e67e22', ec='k', lw=0.4,
                           zorder=6))
    ax.annotate('Tx pad', (cx + 3.5, cy - 0.4), (cx + 5.2, cy - 2.6), color='w',
                fontsize=6.3, ha='center', arrowprops=dict(arrowstyle='-', color='w', lw=0.5),
                zorder=6)
    # via fence around the chip area, open where the two RF lines leave
    gx0, gx1 = cx - 5.5, cx + 5.5
    gy0, gy1 = cy - 4.0, cy + 4.0
    fence(ax, [(gx0, cy + 1.0), (gx0, gy1), (gx1, gy1), (gx1, cy + 1.0)])
    fence(ax, [(gx0, cy - 1.0), (gx0, gy0), (gx1, gy0), (gx1, cy - 1.0)])
    # fence between the RF row and the low-frequency zone, and along the board edge
    fence(ax, [(0.8, LF_H + 1.5), (W - 0.8, LF_H + 1.5)], pitch=1.5)
    fence(ax, [(0.8, LF_H + 1.5), (0.8, H - 0.8), (W - 0.8, H - 0.8),
               (W - 0.8, LF_H + 1.5)], pitch=1.5)

    # ---------------------------------------------------------- low-frequency blocks
    y_top = LF_H - 2.5
    block(ax, XC - 9.5, y_top - 11.5, 19, 11.5,
          'I/Q BASEBAND\n2× ADA4807-2 · 2× TS5A23157\nHPF 33 kHz / 20 Hz · 34 dB · LPF 900 kHz',
          '#d6eaf8', fs=6.0)
    block(ax, XC + 10, y_top - 9.5, 12, 9.5, 'PLL\nADF4159\n+ loop filter', '#fdebd0')
    block(ax, XC + 23, y_top - 5, 7, 5, 'TCXO\n50 MHz', '#fdebd0')
    ax.text(2.0, 12.0, 'free: decoupling and\nanalog test points', color='#a9dfbf',
            fontsize=6.5, zorder=6)
    # signal paths (schematic arrows)
    ar = dict(arrowstyle='->', color='#f7f9f9', lw=0.9)
    ax.annotate('', (XC - 0.5, y_top), (cx - 0.5, cy - CHIP / 2), arrowprops=ar, zorder=6)
    ax.text(cx - 1.0, gy0 - 6.0, 'IFI/IFQ', color='w', fontsize=6, zorder=6, ha='right')
    ax.plot([cx + 1.0, cx + 1.0, cx + 2.8, cx + 2.8, XC + 12], 
            [cy - CHIP / 2, gy0 - 1.0, gy0 - 2.5, LF_H + 0.5, y_top],
            color='w', lw=0.9, zorder=6)
    ax.annotate('', (XC + 12, y_top), (XC + 10.5, y_top + 1.2), arrowprops=ar, zorder=6)
    ax.text(cx + 3.2, gy0 - 6.0, 'DIV_OUT\n÷16, 1.5 GHz\n50 Ω', color='w', fontsize=6,
            zorder=6)
    ax.plot([XC + 14, XC + 14, cx + 5.0, cx + 5.0, cx + 0.25, cx + 0.25],
            [y_top, LF_H - 0.5, LF_H + 2.0, gy1 + 1.5, gy1 + 1.5, cy + CHIP / 2],
            ls='--', color='#f5b041', lw=0.9, zorder=6)
    ax.text(cx - 6.6, gy1 + 2.1, 'V_TUNE (pin 14) on L4', color='#f5b041',
            fontsize=6, zorder=6)
    ax.text(XC - 9.0, y_top - 13.6, '▼ I/Q → MCU ADCs (vias to L4)', color='#d6eaf8', fontsize=6.2,
            zorder=6)
    ax.text(XC + 10.5, y_top - 11.6, '▼ SPI, ref clock ↔ MCU (vias)', color='#fdebd0', fontsize=6.2,
            zorder=6)
    for hx, hy in [(3.5, H - 3.5), (W - 3.5, H - 3.5), (W - 3.5, 3.5), (3.5, 3.5)]:
        ax.add_patch(Circle((hx, hy), 1.6, fc='#bdc3c7', ec='k', lw=0.5, zorder=4))
        ax.add_patch(Circle((hx, hy), 0.8, fc='#1f5e3a', ec='none', zorder=4.5))

    # ---------------------------------------------------------- bottom face
    b = axb
    b.add_patch(Rectangle((0, 0), W, LF_H + 4, fc='#1f5e3a', ec='k', lw=1.2, zorder=0))
    b.plot([0, W], [LF_H + 4] * 2, color='w', lw=0.8, ls=(0, (4, 3)), zorder=1)
    b.text(W / 2, LF_H + 6.2, '— board continues: nothing on L4 under the arrays '
           '(clean ground back) —', ha='center', fontsize=7)
    b.text(1.0, LF_H + 2.4, 'BACK FACE (L4) — all digital   (seen from the top, as if the '
           'board were transparent)', color='w', fontsize=7.5, va='top', zorder=6)

    def bb(x, y, w, h, t, fc, fs=6.6):
        block(b, x, y, w, h, t, fc, fs)
    bb(10.25, 4.25, 15.5, 15.5, 'MCU\nSTM32F723VET6\nLQFP-100 14×14\n2× ADC 2 MS/s · USB-HS PHY',
       '#d5f5e3', 6.8)
    bb(26.7, 6.6, 3.7, 2.9, 'HSE', '#d5f5e3', 5.8)
    bb(66.5, 14.0, 7.0, 4.0, 'SWD\nTag-Connect', '#eaecee', 5.8)
    bb(W / 2 + 2.0 - 5.3, 0, 10.6, 7.9, 'USB-C\n(HS pair)', '#e8daef')
    bb(48.0, 5.4, 2.0, 1.2, 'FB', '#fadbd8', 5.0)
    bb(54.5, 7.5, 3.0, 3.0, 'LDO\nRF', '#fadbd8', 5.2)
    bb(61.5, 7.5, 3.0, 3.0, 'LDO\nD', '#fadbd8', 5.2)
    b.text(52.5, 17.5, 'decoupling, reset, USB ESD\nand 3V3 pours on this face', fontsize=6.5,
           color='w', ha='center', zorder=6)
    for hx, hy in [(3.5, 3.5), (W - 3.5, 3.5)]:
        b.add_patch(Circle((hx, hy), 1.6, fc='#bdc3c7', ec='k', lw=0.5, zorder=4))
        b.add_patch(Circle((hx, hy), 0.8, fc='#1f5e3a', ec='none', zorder=4.5))
    b.set_xlim(-5, W + 2)
    b.set_ylim(-2, LF_H + 8)
    b.set_aspect('equal')
    b.axis('off')

    # ---------------------------------------------------------- dimensions
    def dim(p0, p1, txt, off, vertical=False):
        ax.annotate('', p1, p0, arrowprops=dict(arrowstyle='<->', color='k', lw=0.7))
        m = (np.asarray(p0) + np.asarray(p1)) / 2
        ax.text(m[0] + (off if vertical else 0), m[1] + (0 if vertical else off), txt,
                fontsize=7, ha='center', va='center', rotation=90 if vertical else 0)
    dim((0, -2.5), (W, -2.5), '%.0f mm' % W, -1.3)
    dim((-2.5, 0), (-2.5, H), '%.0f mm' % H, -1.3, vertical=True)
    e_gap = ARRAY_PITCH - 2 * HALF
    dim((RX_C[0] + HALF, Y_RF + HALF + 2.6), (TX_C[0] - HALF, Y_RF + HALF + 2.6),
        'edge gap %.1f mm = %.2f λ' % (e_gap, e_gap / LAM0), 1.0)
    dim((RX_C[0], Y_RF - HALF - 2.2), (TX_C[0], Y_RF - HALF - 2.2),
        'phase-centre spacing %.0f mm = %.1f λ' % (ARRAY_PITCH, ARRAY_PITCH / LAM0), 1.0)

    ax.set_xlim(-5, W + 2)
    ax.set_ylim(-5.5, H + 1.5)
    ax.set_aspect('equal')
    ax.axis('off')
    ax.set_title('Board floorplan v1 — top face (L1), %.0f × %.0f mm, to scale, real array geometry'
                 % (W, H), fontsize=11)

    # ---------------------------------------------------------- chip zoom (schematic)
    z = axz
    S, P = 4.6, 1.1                       # drawn half-size and pin pitch (not to scale)
    z.add_patch(Rectangle((-S, -S), 2 * S, 2 * S, fc='#1b1b1b', ec='k', zorder=3))
    names = {1: 'VCC', 2: 'VEE', 3: 'RX', 4: 'VEE', 5: 'TX_ON', 6: 'IFQ', 7: 'IFI',
             8: 'DIV_OUT', 9: 'VCC_DIV', 10: 'VEE', 11: 'TX', 12: 'VEE', 13: 'R_TUNE',
             14: 'V_TUNE', 15: 'V_PTAT', 16: 'VCC_PTAT'}
    # TSNP-16-9: 5 pads on the RX and TX sides, 3 on the others (datasheet Fig. 3/5)
    sp = 1.25 * P
    pos = {}
    for i in range(5):
        pos[1 + i] = (0, (2 - i) * sp)          # west, top -> bottom
        pos[9 + i] = (2, (i - 2) * sp)          # east, bottom -> top
    for i in range(3):
        pos[6 + i] = (1, (i - 1) * sp)          # south, left -> right
        pos[14 + i] = (3, (1 - i) * sp)         # north, right -> left
    pin_xy = {}
    for p_, (side, o) in pos.items():
        if side == 0:
            xy, t, kw = (-S, o), (-S + 0.25, o), dict(ha='left', va='center')
        elif side == 1:
            xy, t, kw = (o, -S), (o, -S + 0.25), dict(ha='center', va='bottom', rotation=90)
        elif side == 2:
            xy, t, kw = (S, o), (S - 0.25, o), dict(ha='right', va='center')
        else:
            xy, t, kw = (o, S), (o, S - 0.25), dict(ha='center', va='top', rotation=90)
        pin_xy[p_] = xy
        hot = names[p_] in ('RX', 'TX')
        z.plot(*xy, 's', ms=5, color='#f1c40f' if hot else '#bbb', zorder=4)
        z.text(*t, '%d %s' % (p_, names[p_]), fontsize=5.8, zorder=5,
               color='#f7dc6f' if hot else 'w', weight='bold' if hot else None, **kw)
    yr, yt = pin_xy[3][1], pin_xy[11][1]
    z.add_patch(Rectangle((-12.5, yr - 0.3), 12.5 - S, 0.6, fc='#f1c40f', ec='none', zorder=2))
    z.add_patch(Rectangle((S, yt - 0.3), 12.5 - S, 0.6, fc='#f1c40f', ec='none', zorder=2))
    z.add_patch(Rectangle((7.0, yt - 0.55), 1.6, 1.1, fc='#e67e22', ec='k', lw=0.4, zorder=3))
    for x0, x1, y in [(-12.3, -S - 0.4, yr), (S + 0.4, 12.3, yt)]:
        for sg in (+1, -1):
            xs = np.arange(x0, x1, 0.8)
            z.plot(xs, np.full_like(xs, y + sg * 1.1), 'o', ms=2.4, color='#2c3e50', zorder=3)
    z.text(-8.6, yr + 1.6, 'GCPW launch + RX match\n(UG133248 structures,\nre-done for 0.168 mm)',
           fontsize=6.2, ha='center', va='bottom')
    z.text(8.6, yt - 1.6, 'TX match + 3.5 dB pad\n+ GCPW→MSL taper', fontsize=6.2,
           ha='center', va='top')
    z.text(-12.7, yr, 'Rx array\nZin≈40 Ω', fontsize=6.2, ha='right', va='center')
    z.text(12.7, yt, 'Tx array\nZin≈40 Ω', fontsize=6.2, ha='left', va='center')
    z.text(0, -S - 0.6, 'TSNP-16-9 2.4×2.4 mm, centre pad 1.5×1.5 (GND)\n'
           'south: IFQ · IFI · DIV_OUT → corridor → baseband & PLL\n'
           'north: V_TUNE · V_PTAT · VCC_PTAT → loop filter end, via L4',
           fontsize=6.5, ha='center', va='top')
    z.set_xlim(-16, 16)
    z.set_ylim(-9.0, 5.6)
    z.set_aspect('equal')
    z.axis('off')
    z.set_title('BGT24LTR11N16 zone, top view, not to scale\n'
                '(datasheet Fig. 2/3: RX and TX centred on opposite 5-pad sides)',
                fontsize=9.5)

    # ---------------------------------------------------------- stackup
    layers = [  # name, thickness (mm), colour, note   -- Multi-CB 4L-H01
        ('L1  Cu 18 µm + plating → 35 µm', 0.035, '#d4ac0d', 'arrays · feeds · RF chip · analog'),
        ('RO4350B core 168 µm', 0.168, '#f9e79f', 'design Dk 3.66 · tan δ 0.0037'),
        ('IN2  Cu 18 µm — solid GND', 0.018, '#d4ac0d', 'antenna ground + RF reference, never cut'),
        ('FR4 prepreg 1080+2116, 200 µm', 0.2, '#a9dfbf', ''),
        ('FR4 core 710 µm', 0.71, '#7dcea0', 'stiffness'),
        ('FR4 prepreg 1080+2116, 200 µm', 0.2, '#a9dfbf', ''),
        ('IN3  Cu 18 µm — GND', 0.018, '#d4ac0d', 'reference for L4'),
        ('RO4350B core 168 µm', 0.168, '#f9e79f', 'symmetric build: no bow'),
        ('L4  Cu 18 µm + plating → 35 µm', 0.035, '#d4ac0d', 'all digital (MCU, USB, LDOs)'),
    ]
    y = 0
    for name, t, col, note in layers:
        hh = max(t, 0.06) * 1.6
        axs.add_patch(Rectangle((0, y - hh), 1.6, hh, fc=col, ec='k', lw=0.5))
        axs.text(1.7, y - hh / 2, name, fontsize=7.4, va='center')
        axs.text(6.5, y - hh / 2, note, fontsize=6.8, va='center', color='#555')
        y -= hh
    axs.text(0, y - 0.18, 'total ≈ 1.55 mm · through vias only · GND stitching ≤ 1 mm '
             'pitch in RF zone\n50 Ω on L1: MSL 0.35 mm · GCPW 0.315 / gap 0.185 mm '
             '(Multi-CB table, 35 µm Cu)',
             fontsize=7, va='top')
    axs.set_xlim(0, 9.6)
    axs.set_ylim(y - 0.5, 0.1)
    axs.axis('off')
    axs.set_title('Stackup: Multi-CB 4L-H01 (RO4350B 168 µm / FR4 / RO4350B 168 µm)',
                  fontsize=9.5)

    out = ROOT / 'results' / 'hardware' / 'floorplan_v0.png'
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=160, bbox_inches='tight')
    print('board %.1f x %.1f mm, chip at (%.1f, %.1f), Tx in %s, Rx in %s, edge gap %.1f mm'
          % (W, H, *CHIP_C, np.round(TX_IN, 2), np.round(RX_IN, 2), ARRAY_PITCH - 2 * HALF))
    print(out)


if __name__ == '__main__':
    main()
