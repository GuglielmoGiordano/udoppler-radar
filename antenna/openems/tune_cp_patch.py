# -*- coding: utf-8 -*-
"""
Tuning driver for the single 24 GHz CP patch (one openEMS run per call).

    python antenna/openems/tune_cp_patch.py L cut feed_offset [--postproc]

Each run uses its own sim folder ~/openEMS_sims/tune/<L>_<cut>_<feed> and appends
one line of key numbers to antenna/openems/tuning_log.csv. Curves (f, S11, Zin,
AR) are saved next to the sim data as curves.npz for later inspection.

Tuning rules of thumb (corner-truncated, probe-fed patch):
  * CP centre frequency ~ 1/L
  * mode split grows with cut**2: too much -> two S11 dips, too little -> poor AR
  * Re(Zin) grows with feed_offset roughly as sin^2(pi*d/L)
"""
import argparse
import csv
import os
import sys
import time

import matplotlib
matplotlib.use('Agg')
import numpy as np  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from patchsim import CPPatch, Substrate, SimSettings, PatchModel  # noqa: E402

LOG = os.path.join(HERE, 'tuning_log.csv')
SIM_ROOT = os.path.join(os.path.expanduser('~'), 'openEMS_sims', 'tune')
F0 = 24.125e9
SUBSTRATE = Substrate(eps_r=3.66, tan_d=0.0037, h=0.168, size=12.0, name='RO4350B')
FIELDS = ['L', 'cut', 'feed_offset', 'f_S11min_GHz', 'S11min_dB',
          'S11_24.000', 'S11_24.125', 'S11_24.250', 'ReZin_f0', 'ImZin_f0',
          'AR_min_dB', 'f_ARmin_GHz', 'AR_f0_dB', 'AR3dB_band_GHz',
          'gain_f0_dBic', 'sense', 'runtime_min']


def run(L, cut, feed, postproc=False):
    patch = CPPatch(L=L, cut=cut, diagonal=+1, feed_offset=feed, feed_R=50.0)
    sim_path = os.path.join(SIM_ROOT, '%.3f_%.3f_%.3f' % (L, cut, feed))
    model = PatchModel(patch, SUBSTRATE, SimSettings(f0=F0), sim_path).build()
    t0 = time.time()
    if not postproc:
        model.run()
    t_run = (time.time() - t0) / 60

    s11 = model.s11()
    ar = model.axial_ratio(s11)
    ss, sa = s11.summary(F0), ar.summary(F0)
    # co-pol realized gain at broadside, f0 (cheap: from the AR sweep, no full pattern)
    g = np.maximum(ar.gain_rhcp_dbic, ar.gain_lhcp_dbic)
    np.savez(os.path.join(sim_path, 'curves.npz'), f=s11.f, s11_db=s11.s11_db,
             zin=s11.zin, f_ar=ar.f, ar_db=ar.ar_db, gain=g)

    bw = sa['BW_AR_3dB_GHz']
    row = {'L': L, 'cut': cut, 'feed_offset': feed,
           'f_S11min_GHz': '%.3f' % ss['f_min_S11_GHz'], 'S11min_dB': '%.1f' % ss['S11_min_dB'],
           'S11_24.000': '%.1f' % ss['S11_dB_at_24.000GHz'],
           'S11_24.125': '%.1f' % ss['S11_dB_at_24.125GHz'],
           'S11_24.250': '%.1f' % ss['S11_dB_at_24.250GHz'],
           'ReZin_f0': '%.1f' % ss['Zin_at_F0_ohm'][0], 'ImZin_f0': '%.1f' % ss['Zin_at_F0_ohm'][1],
           'AR_min_dB': '%.2f' % sa['AR_min_dB'], 'f_ARmin_GHz': '%.3f' % sa['f_AR_min_GHz'],
           'AR_f0_dB': '%.2f' % sa['AR_at_F0_dB'],
           'AR3dB_band_GHz': '' if bw is None else '%.3f-%.3f' % tuple(bw),
           'gain_f0_dBic': '%.2f' % float(np.interp(F0, ar.f, g)),
           'sense': sa['polarization_sense'], 'runtime_min': '%.1f' % t_run}
    new = not os.path.exists(LOG)
    with open(LOG, 'a', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    print('TUNE RESULT', row)
    return row


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('L', type=float)
    ap.add_argument('cut', type=float)
    ap.add_argument('feed', type=float)
    ap.add_argument('--postproc', action='store_true')
    a = ap.parse_args()
    if a.feed >= a.L / 2 - 0.1:
        sys.exit('feed_offset must be < L/2 - 0.1')
    run(a.L, a.cut, a.feed, a.postproc)
