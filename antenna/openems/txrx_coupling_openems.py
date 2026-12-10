# -*- coding: utf-8 -*-
"""
Tx-Rx coupling of two arrays on the same board (openEMS FDTD)
=============================================================

Two copies of the frozen array (4x4 v2b by default, or the 2x2 ring sub-array with
--sub 2x2) on one RO4350B 0.168 mm board with a common ground. The feeds face each
other (as in the planned floorplan: transceiver between the two apertures):

    Tx  : the array as designed, phase centre at y = +pitch/2, input line pointing -y
    Rx  : --rx rot180 (default)  the same array rotated 180 deg  -> same hand (LHCP)
          --rx mirror            mirrored about the x axis       -> opposite hand (RHCP)
          phase centre at y = -pitch/2, input line pointing +y

Port 1 = Tx input (excited), port 2 = Rx input (matched 50 ohm, passive). Reference
planes: the start of each array's 50 ohm input line (same as the single-array runs).
No far-field or field dumps: only the port voltages/currents are written, so the run
needs well under 1 GB of disk. S22 = S11 by symmetry for --rx rot180 (identical arrays).

    python antenna/openems/txrx_coupling_openems.py --preview              # mesh + estimate
    python antenna/openems/txrx_coupling_openems.py                        # full run
    python antenna/openems/txrx_coupling_openems.py --sub 2x2 --preview    # quick variant
    python antenna/openems/txrx_coupling_openems.py --postproc             # re-read a run

Options: --pitch (phase-centre distance, mm; default 40 for 4x4, keeps the same 14.4 mm
patch-edge gap for 2x2), --gap (patch-edge gap instead of pitch), --rx, --tag.

Outputs: results/antenna/txrx_coupling_<sub>[_tag]/   Sims: ~/openEMS_sims/txrx_coupling_<sub>[_tag]/
"""
import argparse
import csv
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patchsim.geometry import graded_lines  # noqa: E402
from patchsim.ring_subarray import RingSRSubArray  # noqa: E402
from patchsim.ring_array4x4 import RingArray4x4  # noqa: E402
from patchsim.sr_model import SRSubArrayModel, merge_lines, strip_edges  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
L_ARRAY = 3.108                      # patch length of the frozen design (v2b)


def _tbox(b, T):
    (xa, ya), (xb, yb) = T(b[0], b[1]), T(b[2], b[3])
    return (min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb))


class TxRxCouplingModel(SRSubArrayModel):
    """Two copies of an SR layout facing each other; ports 1 (Tx) and 2 (Rx)."""

    def __init__(self, sr, pitch, rx='rot180', board_outline=None, **kw):
        super().__init__(sr, **kw)
        self.pitch, self.rx = pitch, rx
        self.board_outline = board_outline    # (frame, height) in mm, or None

    def _transforms(self):
        P = self.pitch
        tx = lambda x, y: (np.asarray(x), np.asarray(y) + P / 2)            # noqa: E731
        if self.rx == 'mirror':
            rx = lambda x, y: (np.asarray(x), -np.asarray(y) - P / 2)       # noqa: E731
        else:
            rx = lambda x, y: (-np.asarray(x), -np.asarray(y) - P / 2)      # noqa: E731
        return tx, rx

    def pair_layout(self):
        boxes, polys = self._layout()                 # one array, its own frame
        curved = self.curved + self.mitred
        cboxes = list(self.curved_boxes)
        bx0, by0, bx1, by1 = self.board
        self.single_board = self.board
        tx, rx = self._transforms()
        if by0 + self.pitch / 2 <= -(by0 + self.pitch / 2):
            raise ValueError('pitch %.1f mm too small: the two port regions overlap' % self.pitch)
        out = dict(boxes=[], polys=[], curved=[], cboxes=[], ports=[])
        for k, T in enumerate((tx, rx)):
            out['boxes'] += [_tbox(b, T) for b in boxes]
            out['cboxes'] += [_tbox(b, T) for b in cboxes]
            out['polys'] += [T(px, py) for px, py in polys]
            out['curved'] += [T(px, py) for px, py in curved]
            xp, y0 = T(self.x_in, by0)                # port start (inner board edge)
            _, y1 = T(self.x_in, by0 + self.port_len)
            _, yr = T(self.x_in, self.y_ref)
            out['ports'].append(dict(x=float(xp), y0=float(y0), y1=float(y1), y_ref=float(yr)))
        P = self.pitch
        self.board = (bx0, -by1 - P / 2, bx1, by1 + P / 2)
        if self.board_outline is not None:
            # board as in hardware/floorplan.md, in this model's frame (arrays along y,
            # floorplan 'up' = -x since the array inputs sit 0.67 mm above the array axis):
            # 1 lambda frame beyond the outer patches at both ends and on the free (top)
            # side, the rest of the board height (RF row + analog strip, ground continues)
            # on the +x side. Symmetric about y = 0, so the Tx/Rx mirror symmetry is kept.
            frame, height = self.board_outline
            px = np.concatenate([q[0] for q in out['polys']])
            py = np.concatenate([q[1] for q in out['polys']])
            x0 = float(px.min()) - frame
            ye = float(np.abs(py).max()) + frame
            self.board = (x0, -ye, x0 + height, ye)
        self.pair = out
        return out

    def patch_gap(self):
        """Edge-to-edge distance between the nearest patches of Tx and Rx (mm)."""
        ys_tx = np.concatenate([py for px, py in self.pair['polys'][:len(self.pair['polys']) // 2]])
        ys_rx = np.concatenate([py for px, py in self.pair['polys'][len(self.pair['polys']) // 2:]])
        return float(ys_tx.min() - ys_rx.max())

    def build(self):
        from CSXCAD import ContinuousStructure
        from openEMS import openEMS

        s, c = self.sub, self.cfg
        L = self.pair_layout()
        bx0, by0, bx1, by1 = self.board

        self.fdtd = openEMS(NrTS=c.max_timesteps, EndCriteria=c.end_criteria)
        self.fdtd.SetGaussExcite(c.f0, c.fc)
        self.fdtd.SetBoundaryCond(['PML_%d' % c.pml_cells] * 6)
        self.csx = ContinuousStructure()
        self.fdtd.SetCSX(self.csx)
        self.mesh = self.csx.GetGrid()
        self.mesh.SetDeltaUnit(c.unit)
        sub = self.csx.AddMaterial(s.name, epsilon=s.eps_r, kappa=s.kappa(c.f0, 8.854187817e-12))
        sub.AddBox([bx0, by0, 0], [bx1, by1, s.h], priority=0)
        if c.copper_loss:
            metal = self.csx.AddConductingSheet('copper', conductivity=c.cu_sigma, thickness=c.cu_t)
            gnd = self.csx.AddConductingSheet('gnd', conductivity=c.cu_sigma, thickness=c.cu_t)
        else:
            metal = self.csx.AddMetal('copper')
            gnd = self.csx.AddMetal('gnd')
        gnd.AddBox([bx0, by0, 0], [bx1, by1, 0], priority=10)
        for px, py in L['polys'] + L['curved']:
            metal.AddPolygon([px, py], norm_dir='z', elevation=s.h, priority=10)
        for x0, y0, x1, y1 in L['boxes']:
            metal.AddBox([x0, y0, s.h], [x1, y1, s.h], priority=10)

        # ---- mesh (same recipe as the single array, on both copies) -------------------
        boxes = L['boxes']
        xb = [b[0] for b in boxes] + [b[2] for b in boxes]
        yb = [b[1] for b in boxes] + [b[3] for b in boxes]
        cb = np.array(L['cboxes']).reshape(-1, 4)
        for px, py in L['curved']:
            off = ~np.any((px[:, None] > cb[:, 0] + 1e-6) & (px[:, None] < cb[:, 2] - 1e-6) &
                          (py[:, None] > cb[:, 1] + 1e-6) & (py[:, None] < cb[:, 3] - 1e-6), axis=1)
            xb += list(px[off])
            yb += list(py[off])
        for x0, y0, x1, y1 in L['cboxes']:
            xb += list(np.arange(x0, x1 + 1e-9, self.curve_res))
            yb += list(np.arange(y0, y1 + 1e-9, self.curve_res))
        for px, py in L['polys']:
            xb += list(px)
            yb += list(py)
        xb += [bx0, bx1] + [p['x'] for p in L['ports']]
        yb += [by0, by1] + [p['y_ref'] for p in L['ports']]
        kx, ky = strip_edges(boxes, 0), strip_edges(boxes, 1)
        xs = merge_lines(graded_lines(merge_lines(xb, self.min_cell, kx), self.line_res),
                         self.min_cell, kx)
        ys = merge_lines(graded_lines(merge_lines(yb, self.min_cell, ky), self.line_res),
                         self.min_cell, ky)
        for p in L['ports']:                          # >= 5 uniform lines along each port
            lo, hi = sorted((p['y0'], p['y1']))
            ys = merge_lines(np.concatenate([ys[(ys < lo - 1e-6) | (ys > hi + 1e-6)],
                                             np.linspace(lo, hi, 13)]), self.min_cell, ky)
        pad = c.margin + c.pml_cells * c.air_res
        self.mesh.AddLine('x', np.concatenate([xs, [bx0 - pad, bx1 + pad]]))
        self.mesh.AddLine('y', np.concatenate([ys, [by0 - pad, by1 + pad]]))
        self.mesh.AddLine('z', np.linspace(0, s.h, c.sub_cells_z + 1))
        self.mesh.AddLine('z', [-pad, s.h + pad])
        self.mesh.SmoothMeshLines('x', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('y', c.sub_res(s.eps_r), c.growth)
        self.mesh.SmoothMeshLines('z', c.air_res, c.growth)

        # ---- ports: 1 = Tx (excited), 2 = Rx (matched, passive) ---------------------
        w = self.sr.w50
        self.ports = []
        for k, p in enumerate(L['ports']):
            self.ports.append(self.fdtd.AddMSLPort(
                k + 1, metal, [p['x'] - w / 2, p['y0'], s.h], [p['x'] + w / 2, p['y1'], 0], 'y', 'z',
                excite=1 if k == 0 else 0, Feed_R=50, FeedShift=self.port_len / 6,
                MeasPlaneShift=self.port_len / 2, priority=10))
        self.port = self.ports[0]

        n = [len(self.mesh.GetLines(d)) for d in 'xyz']
        self.n_cells = int(np.prod(n))
        print('Mesh: %d x %d x %d = %.2f M cells' % (*n, self.n_cells / 1e6))
        os.makedirs(self.sim_path, exist_ok=True)
        self.csx.Write2XML(os.path.join(self.sim_path, 'model.xml'))
        return self

    def sparams(self, span=1.5e9, n=1201, z_ref=50.0):
        f = np.linspace(self.cfg.f0 - span, self.cfg.f0 + span, n)
        for p, d in zip(self.ports, self.pair['ports']):
            p.CalcPort(self.sim_path, f, ref_impedance=z_ref,
                       ref_plane_shift=abs(d['y_ref'] - d['y0']))
        s11 = self.ports[0].uf_ref / self.ports[0].uf_inc
        s21 = self.ports[1].uf_ref / self.ports[0].uf_inc
        return f, s11, s21

    def is_mirror_symmetric(self):
        bx0, by0, bx1, by1 = self.board
        return self.rx == 'mirror' and abs(by0 + by1) < 1e-6

    def plot_pair(self, out_path, mesh=True):
        L = self.pair
        bx0, by0, bx1, by1 = self.board
        fig, ax = plt.subplots(figsize=(7, 7 * (by1 - by0) / (bx1 - bx0) + 0.8))
        if mesh and self.mesh is not None:
            for x in self.mesh.GetLines('x'):
                ax.axvline(x, color='0.88', lw=0.2, zorder=0)
            for y in self.mesh.GetLines('y'):
                ax.axhline(y, color='0.88', lw=0.2, zorder=0)
        bx0, by0, bx1, by1 = self.board
        ax.add_patch(plt.Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fc='#e8f0e0', ec='g', lw=0.8))
        for px, py in L['polys']:
            ax.fill(px, py, color='#c8a24a', ec='k', lw=0.4)
        for x0, y0, x1, y1 in L['boxes']:
            ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, color='#9c7a1c'))
        for px, py in L['curved']:
            ax.fill(px, py, color='#9c7a1c')
        for k, p in enumerate(L['ports']):
            lo, hi = sorted((p['y0'], p['y1']))
            ax.add_patch(plt.Rectangle((p['x'] - 0.4, lo), 0.8, hi - lo, fill=False, ec='C3', lw=1.2))
            ax.text(p['x'] + 0.8, (lo + hi) / 2, 'port %d (%s)' % (k + 1, 'Tx' if k == 0 else 'Rx'),
                    color='C3', va='center', fontsize=9)
        ax.set_aspect('equal')
        ax.set_xlim(bx0 - 0.5, bx1 + 0.5)
        ax.set_ylim(by0 - 0.5, by1 + 0.5)
        ax.set_xlabel('x (mm)')
        ax.set_ylabel('y (mm)')
        ax.set_title('Tx/Rx coupling model: pitch %.1f mm, patch-edge gap %.1f mm, Rx %s'
                     % (self.pitch, self.patch_gap(), 'rotated 180° (same hand)'
                        if self.rx == 'rot180' else 'mirrored (opposite hand)'), fontsize=9)
        fig.tight_layout()
        fig.savefig(out_path, dpi=150)
        plt.close(fig)


def make_layout(sub):
    if sub == '4x4':
        return RingArray4x4(d=7.5, L=L_ARRAY).build()
    return RingSRSubArray(d=7.5, L=L_ARRAY).build()


def half_extent(sr):
    pc = np.vstack([np.c_[sr.patch_outline(c, r)] for _, c, r, _ in sr.elements])
    return float(np.abs(pc[:, 1]).max())


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    ap.add_argument('--sub', choices=('4x4', '2x2'), default='4x4')
    ap.add_argument('--pitch', type=float, default=None, help='phase-centre distance, mm')
    ap.add_argument('--gap', type=float, default=14.4, help='patch-edge gap, mm (if no --pitch)')
    ap.add_argument('--rx', choices=('rot180', 'mirror'), default='mirror')
    ap.add_argument('--board', action='store_true',
                    help='full board outline of hardware/floorplan.md (90.4 x 67.2 mm, 1 lambda frame)')
    ap.add_argument('--frame', type=float, default=12.4, help='board frame beyond outer patches, mm')
    ap.add_argument('--board-height', type=float, default=67.2, help='board height, mm')
    ap.add_argument('--tag', default='')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--preview', action='store_true')
    g.add_argument('--postproc', action='store_true')
    a = ap.parse_args()

    sr = make_layout(a.sub)
    pitch = a.pitch if a.pitch is not None else a.gap + 2 * half_extent(sr)
    name = 'txrx_coupling_%s' % a.sub + ('_' + a.tag if a.tag else '')
    out = os.path.join(REPO_ROOT, 'results', 'antenna', name)
    sim = os.path.join(os.path.expanduser('~'), 'openEMS_sims', name)
    os.makedirs(out, exist_ok=True)
    m = TxRxCouplingModel(sr, pitch, rx=a.rx, sim_path=sim, min_cell=0.03,
                          board_outline=(a.frame, a.board_height) if a.board else None).build()
    bx0, by0, bx1, by1 = m.board
    print('board %.1f x %.1f mm (along the array axis x across)' % (by1 - by0, bx1 - bx0))
    m.plot_pair(os.path.join(out, 'geometry_mesh.png'))
    # cost estimate from the v2b run: 116 MCell/s, ~69k timesteps for the 4x4
    est_h = m.n_cells * 69360 / 116e6 / 3600
    print('pitch %.2f mm, patch-edge gap %.2f mm, Rx %s' % (pitch, m.patch_gap(), a.rx))
    print('estimate: %.1f M cells, ~%.1f GB RAM, ~%.1f h (at the v2b speed and step count)'
          % (m.n_cells / 1e6, m.n_cells * 60 / 1e9, est_h))
    if a.preview:
        return
    if not a.postproc:
        m.run()
    if os.path.exists(os.path.join(sim, 'ABORT')):
        print('note: run was stopped by the ABORT file (watchdog); results may be truncated')
    f, s11, s21 = m.sparams()
    sym = m.is_mirror_symmetric()
    # 2-port matrix. Reciprocity gives S12 = S21. With Rx the exact mirror of Tx on a
    # board symmetric about the mirror line, the structure is symmetric, so S22 = S11.
    s12 = s21
    s22 = s11 if sym else np.full_like(s11, np.nan)
    with open(os.path.join(out, 'sparams.csv'), 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['f_Hz', 'S11_re', 'S11_im', 'S21_re', 'S21_im'])
        w.writerows(zip(f, s11.real, s11.imag, s21.real, s21.imag))
    with open(os.path.join(out, 'txrx_coupling.s2p'), 'w') as fh:
        fh.write('! Tx/Rx coupling, %s arrays v2b, Rx %s, board %.1f x %.1f mm, openEMS FDTD\n'
                 % (a.sub, a.rx, by1 - by0, bx1 - bx0))
        fh.write('! port 1 = Tx array input, port 2 = Rx array input (start of the 50 ohm lines)\n')
        fh.write('! S12 = S21 by reciprocity; S22 = S11 by the Tx/Rx mirror symmetry '
                 '(single run, port 1 excited)\n' if sym else
                 '! S22 not computed (structure not symmetric): written as NaN\n')
        fh.write('# Hz S RI R 50\n')
        for k in range(len(f)):
            fh.write('%.6e %.8e %.8e %.8e %.8e %.8e %.8e %.8e %.8e\n' % (
                f[k], s11[k].real, s11[k].imag, s21[k].real, s21[k].imag,
                s12[k].real, s12[k].imag, s22[k].real, s22[k].imag))
    with open(os.path.join(out, 'sparams.csv'), 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['f_Hz', 'S11_re', 'S11_im', 'S21_re', 'S21_im'])
        w.writerows(zip(f, s11.real, s11.imag, s21.real, s21.imag))
    db = lambda x: 20 * np.log10(np.abs(x))      # noqa: E731
    band = (f >= 24.05e9) & (f <= 24.25e9)
    summ = dict(sub=a.sub, rx=a.rx, pitch_mm=pitch, patch_edge_gap_mm=m.patch_gap(),
                board_mm=[by1 - by0, bx1 - bx0], mirror_symmetric=sym,
                cells=m.n_cells, S21_dB_f0=float(np.interp(m.cfg.f0, f, db(s21))),
                S21_dB_max_chirp_band=float(db(s21)[band].max()),
                isolation_dB_min_chirp_band=float(-db(s21)[band].max()),
                S11_dB_max_chirp_band=float(db(s11)[band].max()))
    with open(os.path.join(out, 'summary.json'), 'w') as fh:
        json.dump(summ, fh, indent=2)
    fig, axs = plt.subplots(2, 2, figsize=(10, 6.4), sharex=True)
    note = ' (= S11, symmetry)' if sym else ''
    for ax, y, lab in ((axs[0, 0], s11, 'S11 (Tx input)'), (axs[0, 1], s12, 'S12 (= S21, reciprocity)'),
                       (axs[1, 0], s21, 'S21 (Tx → Rx coupling)'), (axs[1, 1], s22, 'S22 (Rx input)' + note)):
        ax.plot(f / 1e9, db(y), color='k', lw=1.2)
        ax.axvspan(24.05, 24.25, color='0.85', label='24.05–24.25 GHz')
        ax.set_title(lab, fontsize=10)
        ax.set_ylabel('dB')
        ax.grid(alpha=.3)
    for ax in axs[1]:
        ax.set_xlabel('Frequency (GHz)')
    axs[0, 0].legend(fontsize=8)
    fig.suptitle('Tx/Rx %s arrays on the board (%.1f × %.1f mm), patch-edge gap %.1f mm, Rx %s: '
                 'isolation ≥ %.1f dB in band' % (a.sub, by1 - by0, bx1 - bx0, m.patch_gap(),
                 'mirrored (opposite hand)' if a.rx == 'mirror' else 'rotated 180°',
                 summ['isolation_dB_min_chirp_band']), fontsize=10)
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'sparams_2port.png'), dpi=150)
    print(json.dumps(summ, indent=1))


if __name__ == '__main__':
    main()
