"""Plot the U1 RF launch area of a board file (F.Cu: zone fills, tracks, pads, vias).
    python results/hardware/chip_launch/plot_kicad_launch_area.py BOARD.kicad_pcb OUT.png"""
import sys, math
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'hardware', 'kicad'))
import sexpr, patch_rf_match as P
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Circle
B = sexpr.parse(open(sys.argv[1]).read())
X0, X1, Y0, Y1 = 137.6, 152.8, 122.6, 126.5
fig, ax = plt.subplots(figsize=(15, 4.6))
for z in sexpr.find(B, 'zone'):
    for fpoly in sexpr.find(z, 'filled_polygon'):
        if str(sexpr.first(fpoly, 'layer')[1]) != 'F.Cu': continue
        pts = [(float(q[1]), float(q[2])) for q in sexpr.find(sexpr.first(fpoly, 'pts'), 'xy')]
        ax.add_patch(Polygon(pts, closed=True, fc='#9aa7b1', ec='none'))
col = {'RF_TX': '#c8a24a', 'RF_RX': '#c8a24a'}
for e in sexpr.find(B, 'segment'):
    if str(sexpr.first(e, 'layer')[1]) != 'F.Cu': continue
    a, b = P.xy(e, 'start'), P.xy(e, 'end'); w = float(sexpr.first(e, 'width')[1])
    n = P.netname(e, {})
    ax.plot([a[0], b[0]], [a[1], b[1]], lw=w * 72 * fig.get_size_inches()[0] / (X1 - X0) / 1.0 * 0.0, color='k')
    import numpy as np
    d = np.array(b) - np.array(a); L = np.hypot(*d)
    if L == 0: continue
    nrm = np.array([-d[1], d[0]]) / L * w / 2
    ax.add_patch(Polygon([a + nrm, b + nrm, b - nrm, a - nrm], fc=col.get(n, '#7a8a5a'), ec='none'))
    for c in (a, b): ax.add_patch(Circle(c, w / 2, fc=col.get(n, '#7a8a5a'), ec='none'))
for f in sexpr.find(B, 'footprint'):
    fx, fy, rot = P.fp_pos(f)
    for p in sexpr.find(f, 'pad'):
        if 'F.Cu' not in [str(x) for x in sexpr.first(p, 'layers')[1:]] and '*.Cu' not in [str(x) for x in sexpr.first(p, 'layers')[1:]]: continue
        px, py = P.xy(p, 'at'); w, h = map(float, sexpr.first(p, 'size')[1:3])
        n = P.netname(p, {})
        c, s = math.cos(math.radians(-rot)), math.sin(math.radians(-rot))
        T = lambda u, v: (fx + (px + u) * c - (py + v) * s, fy + (px + u) * s + (py + v) * c)
        prim = sexpr.first(p, 'primitives')
        if prim:
            for g in sexpr.find(prim, 'gr_poly'):
                pts = [T(float(q[1]), float(q[2])) for q in sexpr.find(sexpr.first(g, 'pts'), 'xy')]
                ax.add_patch(Polygon(pts, fc='#e0a020', ec='k', lw=0.4))
        else:
            fc = col.get(n, '#9aa7b1' if n == 'GND' else '#7a8a5a')
            ax.add_patch(Polygon([T(-w/2,-h/2), T(w/2,-h/2), T(w/2,h/2), T(-w/2,h/2)], fc=fc, ec='k', lw=0.3))
for v in sexpr.find(B, 'via'):
    (x, y) = P.xy(v, 'at'); d = float(sexpr.first(v, 'size')[1])
    ax.add_patch(Circle((x, y), d / 2, fc='#555', ec='k', lw=0.3)); ax.add_patch(Circle((x, y), 0.125, fc='w', ec='none'))
ax.set_xlim(X0, X1); ax.set_ylim(Y1, Y0); ax.set_aspect('equal')
ax.set_xlabel('x (mm, KiCad)'); ax.set_ylabel('y (mm)')
for x, t in ((141.4, 'MN2: RX matching (0.198 / 0.483 mm)'), (149.0, 'MN1: TX matching (0.222 / 0.462 mm)')):
    ax.text(x, 122.8, t, ha='center', fontsize=9)
ax.text(145.2, 126.35, 'U1', ha='center', fontsize=10, weight='bold')
ax.text(138.3, 124.25, 'Rx array\nport', fontsize=8, ha='center'); ax.text(152.2, 124.25, 'Tx array\nport', fontsize=8, ha='center')
ax.set_title('L1 (F.Cu) after the edit, zones refilled: matching pads (orange), 0.315 GCPW, GND pour 0.35 mm beside the matching / 0.185 mm along the GCPW, via fence', fontsize=9)
fig.tight_layout(); fig.savefig(sys.argv[2], dpi=170); print(sys.argv[2])
