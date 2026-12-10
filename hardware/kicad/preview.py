# -*- coding: utf-8 -*-
"""Quick matplotlib preview of the generated copper (no KiCad needed).

    python hardware/kicad/preview.py [x0 y0 x1 y1]  -> results/hardware/kicad_preview.png
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_kicad as g  # noqa: E402


def main():
    g.board()
    box = [float(v) for v in sys.argv[1:5]] if len(sys.argv) >= 5 else [0, 0, g.W, g.H]
    fig, ax = plt.subplots(figsize=(16, 16 * (box[3] - box[1]) / (box[2] - box[0])))
    ax.add_patch(Rectangle((0, 0), g.W, g.H, fill=False, lw=1, ec='k'))
    for p in g.PADLIST:
        col = {'F': '#d04040', 'B': '#3060d0'}
        c = '#888888' if len(p['layers']) == 2 else col[next(iter(p['layers']))]
        if p['kind'] == 'np_thru_hole':
            ax.add_patch(Circle((p['x'], p['y']), p['w'] / 2, fc='k', ec='none'))
        elif p['shape'] == 'circle':
            ax.add_patch(Circle((p['x'], p['y']), p['w'] / 2, fc=c, ec='none', alpha=0.7))
        else:
            ax.add_patch(Rectangle((p['x'] - p['w'] / 2, p['y'] - p['h'] / 2), p['w'], p['h'],
                                   fc=c, ec='none', alpha=0.7))
    for a, b, w, layer, net in g.TRACKS:
        c = '#e05050' if layer.startswith('F') else '#4070e0'
        ax.plot([a[0], b[0]], [a[1], b[1]], color=c, lw=w * 72 / 25.4 * 16 * 1.0 / ((box[2] - box[0]) / 16 * 25.4 / 25.4) / 2.6,
                solid_capstyle='round', alpha=0.75)
    for x, y, net in g.VIAS:
        ax.add_patch(Circle((x, y), g.VIA[0] / 2, fc='#c8a000', ec='k', lw=0.3))
    for ref, d in g.PADS.items():
        if d:
            xs = [v[0] for v in d.values()]
            ys = [v[1] for v in d.values()]
            ax.text(sum(xs) / len(xs), sum(ys) / len(ys), ref, fontsize=6, ha='center',
                    va='center', color='k', clip_on=True)
    ax.set_xlim(box[0], box[2])
    ax.set_ylim(box[1], box[3])
    ax.set_aspect('equal')
    out = HERE.parents[1] / 'results' / 'hardware' / 'kicad_preview.png'
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=110, bbox_inches='tight')
    print(out)


if __name__ == '__main__':
    main()
