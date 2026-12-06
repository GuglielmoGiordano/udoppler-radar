# -*- coding: utf-8 -*-
"""50 ohm lines on the Multi-CB 4L-H01 stackup (RO4350B 168 um, top layer over IN2).

Quasi-static, zero metal thickness: Hammerstad-Jensen microstrip (patchsim.feed)
and conformal-mapping grounded CPW (Wadell, Transmission Line Design Handbook,
eq. 3.4.3.1). Two Dk values: 3.66 = Rogers design Dk (what every openEMS run of
this project uses), 3.48 = process Dk (what Multi-CB uses in its impedance table).

    python hardware/stackup/lines_4lh01.py
"""
from pathlib import Path
import sys

import numpy as np
from scipy.optimize import brentq
from scipy.special import ellipk

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'antenna' / 'openems'))
from patchsim.feed import msl_width, msl_z0   # noqa: E402

H = 0.168   # mm, RO4350B core L1-IN2


def _kk(k):
    """K(k)/K(k') with modulus k (scipy uses the parameter m = k^2)."""
    return ellipk(k ** 2) / ellipk(1 - k ** 2)


def gcpw_z0(w, g, h=H, er=3.66):
    a, b = w / 2, w / 2 + g
    k = a / b
    k3 = np.tanh(np.pi * a / (2 * h)) / np.tanh(np.pi * b / (2 * h))
    r1, r3 = _kk(k), _kk(k3)
    eeff = (1 + er * r3 / r1) / (1 + r3 / r1)
    return 60 * np.pi / np.sqrt(eeff) / (r1 + r3), eeff


def gcpw_width(z0, g, h=H, er=3.66):
    return brentq(lambda w: gcpw_z0(w, g, h, er)[0] - z0, 0.02, 3.0)


if __name__ == '__main__':
    print('Multi-CB 4L-H01 reference values (Dk 3.48, 35 um Cu): MSL 50 ohm 0.350 mm, '
          'GCPW 50 ohm 0.315 / gap 0.185 mm, 90 ohm diff 0.315 / 0.265 mm')
    for er in (3.66, 3.48):
        print('\nDk %.2f' % er)
        print('  MSL  50 ohm: w = %.3f mm' % msl_width(50, H, er))
        print('  MSL  0.350 mm -> %.1f ohm' % msl_z0(0.350, H, er))
        for g in (0.15, 0.185, 0.20, 0.25):
            w = gcpw_width(50, g, er=er)
            print('  GCPW 50 ohm, gap %.3f: w = %.3f mm (eps_eff %.2f)'
                  % (g, w, gcpw_z0(w, g, er=er)[1]))
        z, _ = gcpw_z0(0.315, 0.185, er=er)
        print('  GCPW 0.315 / 0.185 -> %.1f ohm' % z)
