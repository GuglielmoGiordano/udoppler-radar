# -*- coding: utf-8 -*-
"""
T-junction of the corporate feed at 24 GHz — 3-port openEMS model
==================================================================

Equal-split reactive T with a quarter-wave transformer on the input stem
(35.4 Ω: two 50 Ω outputs in parallel = 25 Ω → 50 Ω). Port 1 = input,
ports 2/3 = outputs, all de-embedded (see patchsim/tjunction.py).

    python antenna/openems/tjunction_24ghz.py                 # 35.4 Ω, λg/4
    python antenna/openems/tjunction_24ghz.py --ls 1.70       # shorter stem
    python antenna/openems/tjunction_24ghz.py --zs 33 --ls 1.75
    python antenna/openems/tjunction_24ghz.py --preview       # geometry + mesh only

What to look for: |S11| < -20 dB over 24.00–24.25 GHz, |S21| = |S31| ≈ -3.01 dB,
phase(S21) = phase(S31). The junction discontinuity shifts the optimum stem
length slightly from the textbook λg/4 → tune --ls (and --zs) here once, then
reuse the numbers in the whole tree.

Each run appends a row to antenna/openems/tjunction_log.csv; plots go to
results/antenna/feed/tjunction/<tag>/.
"""
import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patchsim.tjunction import TJunction, TJunctionModel  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
LOG = os.path.join(HERE, 'tjunction_log.csv')


def run(zs=35.36, ls=None, mode='full'):
    tag = 'zs%.1f_ls%s' % (zs, 'auto' if ls is None else '%.3f' % ls)
    out = os.path.join(REPO_ROOT, 'results', 'antenna', 'feed', 'tjunction', tag)
    sim = os.path.join(os.path.expanduser('~'), 'openEMS_sims', 'tjunction', tag)
    os.makedirs(out, exist_ok=True)
    m = TJunctionModel(TJunction(z_s=zs, len_s=ls), sim_path=sim).build()
    m.plot_geometry(os.path.join(out, 'geometry_mesh.png'))
    if mode == 'preview':
        return None
    if mode == 'full':
        m.run()
    r = m.sparams()
    r.plot(os.path.join(out, 'sparams.png'))
    s = r.summary()
    s['geometry_mm'] = {k: round(float(v), 4) for k, v in m.geom.items()}
    with open(os.path.join(out, 'summary.json'), 'w') as fh:
        json.dump(s, fh, indent=2)
    row = {'zs': zs, 'ls': round(m.geom['ls'], 4), 'ws': round(m.geom['ws'], 4)}
    row.update({k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()
                if k != 'geometry_mm'})
    new = not os.path.exists(LOG)
    with open(LOG, 'a', newline='') as fh:
        wr = csv.DictWriter(fh, fieldnames=list(row))
        if new:
            wr.writeheader()
        wr.writerow(row)
    print('\n=========== T-junction %s ===========' % tag)
    for k, v in row.items():
        print('%-28s %s' % (k, v))
    print('Results in', out)
    return s


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Corporate-feed T-junction @ 24 GHz (openEMS)')
    ap.add_argument('--zs', type=float, default=35.36, help='stem transformer impedance, Ω')
    ap.add_argument('--ls', type=float, default=None, help='stem transformer length, mm')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--preview', action='store_true')
    g.add_argument('--postproc', action='store_true')
    a, _ = ap.parse_known_args()
    run(a.zs, a.ls, 'preview' if a.preview else 'postproc' if a.postproc else 'full')
