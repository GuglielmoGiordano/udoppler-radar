"""Convergence check of the Tx/Rx coupling run (board_frame): S-parameters from the port
time signals truncated at 60k and 66k timesteps vs the full run (71.2k, -33.2 dB).
Truncated copies of the port files go to ~/openEMS_sims/txrx_coupling_4x4_board_frame_trunc/."""
import os, sys, glob, shutil, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import txrx_coupling_openems as T
SIM = os.path.expanduser('~/openEMS_sims/txrx_coupling_4x4_board_frame')
DT = 6.52673e-14
sr = T.make_layout('4x4')
pitch = 14.4 + 2 * T.half_extent(sr)
res = {}
for N in (60000, 66000, None):
    tmp = os.path.join(SIM + '_trunc', str(N))
    os.makedirs(tmp, exist_ok=True)
    for f in glob.glob(SIM + '/port_*'):
        lines = open(f).read().splitlines()
        hdr = [l for l in lines if l.startswith('%')]
        dat = [l for l in lines if not l.startswith('%') and l.strip()]
        if N is not None:
            dat = [l for l in dat if float(l.split()[0]) <= N * DT * 1.0000001]
        open(os.path.join(tmp, os.path.basename(f)), 'w').write('\n'.join(hdr + dat) + '\n')
    m = T.TxRxCouplingModel(sr, pitch, rx='mirror', sim_path=tmp, min_cell=0.03,
                            board_outline=(12.4, 50.4)).build()
    f, s11, s21 = m.sparams()
    res[N] = (f, s11, s21)
f = res[None][0]; band = (f >= 24.05e9) & (f <= 24.25e9)
db = lambda x: 20*np.log10(np.abs(x))
for N in (60000, 66000):
    print(N, 'max|dS21| %.2f dB, max|dS11| %.2f dB, S21max %.2f' % (
        np.abs(db(res[N][2])-db(res[None][2]))[band].max(),
        np.abs(db(res[N][1])-db(res[None][1]))[band].max(), db(res[N][2])[band].max()))
s11, s21 = res[None][1], res[None][2]
i = np.argmin(abs(f-24.15e9))
print('full: S11 band min %.2f max %.2f @24.15 %.2f; S21 band min %.2f max %.2f @24.15 %.2f' % (
    db(s11)[band].min(), db(s11)[band].max(), db(s11)[i], db(s21)[band].min(), db(s21)[band].max(), db(s21)[i]))
# wider view: where is S21 max overall
j = np.argmax(db(s21)); print('S21 global max %.2f dB at %.3f GHz' % (db(s21)[j], f[j]/1e9))
