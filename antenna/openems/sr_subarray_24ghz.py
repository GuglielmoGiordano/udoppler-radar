# -*- coding: utf-8 -*-
"""
2x2 sequential-rotation (SR) sub-array: feed layout at 24 GHz
=============================================================

Lays out the feed of one 2x2 CP sub-array (no FDTD yet): four corner-cut
patches rotated 0/90/180/270°, fed with 0/90/180/270° delays so that the
residual cross-pol of each patch cancels at broadside.

    python antenna/openems/sr_subarray_24ghz.py              # d = 7.5 mm (0.6 λ0)
    python antenna/openems/sr_subarray_24ghz.py --d 8.1      # other spacing

What it does: solves the BL/TR jog (x1) and the stem meander (m) so the
electrical lengths from the sub-array input node M give the SR phases at f0,
runs a spacing DRC (0.5 mm = 3h between lines and to foreign patches), checks
the array axial ratio across the band with 3 dB AR elements, and saves the
layout to results/antenna/feed/sr_subarray/.

Feed topology (circuit level):
    input 50 Ω → 33 Ω × 1.95 mm (openEMS-tuned T) → T at M → two 50 Ω stems (A meandered, +λg/2)
    → T at A and B → 70.7 Ω λg/4 on each arm → 50 Ω line → 94 Ω × 2.24 mm
    transformer → patch edge.
Assumptions: ideal T-junctions (no discontinuity), Hammerstad-Jensen lines,
no coupling. The T at M uses the openEMS-tuned stem (tjunction_24ghz.py);
sr_subarray_openems.py validates the whole sub-array full-wave.
"""
import argparse
import json
import os
import sys

import numpy as np
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patchsim.sr_subarray import SRSubArray, check_sr_phasing  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUT = os.path.join(REPO_ROOT, 'results', 'antenna', 'feed', 'sr_subarray')


def main(d=7.5, show=True):
    os.makedirs(OUT, exist_ok=True)
    s = SRSubArray(d=d).build(verbose=True)
    viol = s.drc() or []
    print('DRC violations:', viol if viol else 'none')
    band = []
    for f in (24.0e9, 24.125e9, 24.25e9):
        sf = SRSubArray(d=d, f0=f)
        sf.sections = s.sections
        ph = sf.phase_from_M()
        dl = {k: ph[k] - ph['TL'] for k in ph}
        co, x = check_sr_phasing(s, dl, element_ar_db=3.0)
        band.append({'f_GHz': f / 1e9, 'delays_deg': {k: round(v, 1) for k, v in dl.items()},
                     'array_AR_dB_with_3dB_elements': round(20 * np.log10((co + x) / (co - x)), 3)})
        print('%.3f GHz  delays %s  array AR %.3f dB' % (f / 1e9, band[-1]['delays_deg'],
                                                       band[-1]['array_AR_dB_with_3dB_elements']))
    tag = 'd%.2f' % d
    s.plot(out_path=os.path.join(OUT, 'layout_%s.png' % tag))
    summary = {'d_mm': d, 'x1_mm': round(s._x1, 4), 'meander_m_mm': round(s._m, 4),
               'drc_violations': viol, 'band': band,
               'sections': [{'name': x.name, 'Z_ohm': x.z, 'w_mm': round(float(x.width), 4),
                             'len_mm': round(float(x.length), 4)} for x in s.sections]}
    with open(os.path.join(OUT, 'summary_%s.json' % tag), 'w') as fh:
        json.dump(summary, fh, indent=2)
    print('Results in', OUT)
    if show:
        plt.show()
    return s


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='2x2 SR sub-array feed layout @ 24 GHz')
    ap.add_argument('--d', type=float, default=7.5, help='element spacing, mm')
    a, _ = ap.parse_known_args()
    main(a.d)
