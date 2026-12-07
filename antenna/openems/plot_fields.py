# -*- coding: utf-8 -*-
"""
Field maps of a 2x2 SR sub-array run made with ``--fields``
===========================================================

Reads the frequency-domain HDF5 dumps written by SRSubArrayModel(dump_fields=True)
(E_sub = E at mid-substrate, E_air = E just above the copper, J_cu = surface
current on the copper plane; each at 24.0 / 24.125 / 24.25 GHz) and writes:

  E_sub_<f>.png, E_air_<f>.png   |E| in dB, normalised to the plane maximum,
                                 common scale -40..0 dB, metal outline on top
                                 → coupling between lines, lines→patches, edges
  J_<f>.png                      |J| in dB + instantaneous J arrows
  J_phases_f0.png                J arrows at wt = 0/90/180/270 deg on the patches
  J_rotation_f0.gif              animation over one period (CP rotation)

    python antenna/openems/plot_fields.py --feed ring --zin 50 --L 3.098 --tag arcs

Geometry arguments must match the run (they only rebuild the outline, no FDTD).
"""
import argparse
import os
import sys

import h5py
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.path import Path  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sr_subarray_openems import FEEDS  # noqa: E402
from patchsim.sr_model import SRSubArrayModel  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))


def read_fd_dump(fn):
    """Returns x, y (mm), list of (freq, field[ny, nx, 3] complex) for a z-plane dump."""
    with h5py.File(fn, 'r') as f:
        mesh = [np.asarray(f['Mesh'][k][:], float) for k in ('x', 'y', 'z')]
        if np.ptp(mesh[0]) < 1.0:                  # stored in metres → mm
            mesh = [m * 1e3 for m in mesh]
        fd = f['FieldData']['FD']
        out = []
        if any(k.endswith('_real') for k in fd.keys()):          # older layout: re/im split
            names = sorted({k.rsplit('_', 1)[0] for k in fd.keys()}, key=lambda s: int(s[1:]))
            for n in names:
                re, im = fd[n + '_real'], fd[n + '_imag']
                freq = float(np.atleast_1d(re.attrs.get('frequency', np.nan))[0])
                out.append((freq, re[:] + 1j * im[:]))
        else:                                                    # complex datasets f0, f1, ... (N,X,Y,Z)
            for n in sorted(fd.keys(), key=lambda s: int(s[1:])):
                d = fd[n]
                freq = float(np.atleast_1d(d.attrs.get('frequency', np.nan))[0])
                out.append((freq, d[:]))
    nx, ny, nz = (len(m) for m in mesh)
    fields = []
    for freq, a in out:
        a = np.squeeze(a)
        # bring to (ny, nx, 3) whatever the stored axis order is
        ax_c = [i for i, s in enumerate(a.shape) if s == 3 and s not in (nx, ny)]
        ax_c = ax_c[0] if ax_c else a.shape.index(3)
        a = np.moveaxis(a, ax_c, -1)
        if a.shape[:2] == (nx, ny):
            a = np.transpose(a, (1, 0, 2))
        assert a.shape[:2] == (ny, nx), (a.shape, nx, ny)
        fields.append((freq, a))
    return mesh[0], mesh[1], fields


def metal_mask(model, X, Y):
    boxes, polys = model._layout()
    pts = np.c_[X.ravel(), Y.ravel()]
    m = np.zeros(X.size, bool)
    for x0, y0, x1, y1 in boxes:
        m |= (pts[:, 0] >= x0) & (pts[:, 0] <= x1) & (pts[:, 1] >= y0) & (pts[:, 1] <= y1)
    for px, py in list(polys) + list(model.curved) + list(getattr(model, 'mitred', [])):
        m |= Path(np.c_[px, py]).contains_points(pts, radius=1e-6)
    bx0, by0 = model.board[:2]
    w = model.sr.w50
    m |= (np.abs(pts[:, 0] - model.x_in) <= w / 2) & (pts[:, 1] >= by0) & \
         (pts[:, 1] <= by0 + model.port_len)
    return m.reshape(X.shape)


def patch_currents(sr, x, y, J, ring_order=('BL', 'TL', 'TR', 'BR')):
    """Per-patch power share (∫|J|² over the patch) and the phase of the current
    projected on each patch's own rotated axis.

    In a sequentially rotated array the local-frame current of element k is the
    reference one times exp(-j·delay_k), so with u(α) = the reference x-axis rotated
    by the element rotation α, arg ∫J·u(α) dA relative to the first tap gives the
    feed delay actually reaching the patch. Ideal along the ring: 0/-90/-180/-270."""
    X, Y = np.meshgrid(x, y)
    A = np.gradient(x)[None, :] * np.gradient(y)[:, None]
    P = np.sum(np.abs(J[..., :2]) ** 2, axis=-1) * A
    half = sr.L / 2 + 0.02
    res = {}
    for n, c, rot, _ in sr.elements:
        m = (np.abs(X - c[0]) <= half) & (np.abs(Y - c[1]) <= half)
        out = {'P': float(P[m].sum())}
        for sgn, key in ((1, 'ccw'), (-1, 'cw')):
            a = np.deg2rad(sgn * rot)
            u = np.array([np.cos(a), np.sin(a)])
            out['I_' + key] = complex(np.sum((J[..., 0] * u[0] + J[..., 1] * u[1])[m] * A[m]))
        res[n] = out
    ptot = sum(r['P'] for r in res.values())
    ideal = {n: -90.0 * k for k, n in enumerate(ring_order)}
    summary = {'share_dB': {n: 10 * np.log10(res[n]['P'] / ptot) for n in ring_order}}
    for key in ('ccw', 'cw'):
        ref = np.angle(res[ring_order[0]]['I_' + key], deg=True)
        ph = {n: float((np.angle(res[n]['I_' + key], deg=True) - ref + 180) % 360 - 180)
              for n in ring_order}
        err = {n: float((ph[n] - ideal[n] + 180) % 360 - 180) for n in ring_order}
        summary['phase_rel_deg_' + key] = ph
        summary['phase_err_deg_' + key] = err
        summary['rms_err_' + key] = float(np.sqrt(np.mean([e ** 2 for e in err.values()])))
    best = min(('ccw', 'cw'), key=lambda k: summary['rms_err_' + k])
    summary['rotation_convention'] = best
    summary['phase_rel_deg'] = summary['phase_rel_deg_' + best]
    summary['phase_err_deg'] = summary['phase_err_deg_' + best]
    return summary


def db_map(ax, x, y, val, mask, title, vmin=-40):
    v = 20 * np.log10(np.abs(val) / np.abs(val).max() + 1e-30)
    im = ax.pcolormesh(x, y, v, cmap='inferno', vmin=vmin, vmax=0, shading='auto')
    ax.contour(x, y, mask.astype(float), levels=[0.5], colors='c', linewidths=0.6)
    ax.set_aspect('equal')
    ax.set_title(title, fontsize=9)
    ax.set_xlabel('x (mm)')
    ax.set_ylabel('y (mm)')
    return im


def main(feed, tag, geom, out_dir=None):
    sub = ('' if feed == 'corporate' else '_' + feed) + ('_' + tag if tag else '')
    base = 'subarray_2x2'
    sim = os.path.join(os.path.expanduser('~'), 'openEMS_sims', base + sub)
    out = out_dir or os.path.join(REPO_ROOT, 'results', 'antenna', base + sub, 'fields')
    os.makedirs(out, exist_ok=True)
    sr = FEEDS[feed](d=7.5, **{k: v for k, v in geom.items() if v is not None}).build()
    model = SRSubArrayModel(sr, sim_path=sim, min_cell=0.03)
    model._layout()

    saved = []
    for name, label in (('E_sub', 'E at mid-substrate (z = h/2)'),
                        ('E_air', 'E just above the copper (z = h + 0.05 mm)')):
        x, y, flds = read_fd_dump(os.path.join(sim, name + '.h5'))
        X, Y = np.meshgrid(x, y)
        mask = metal_mask(model, X, Y)
        for freq, a in flds:
            mag = np.sqrt(np.sum(np.abs(a) ** 2, axis=-1))
            fig, ax = plt.subplots(figsize=(7.5, 7), num=name, clear=True)
            im = db_map(ax, x, y, mag, mask, '|E| (dB, norm.)  %s  @ %.3f GHz' % (label, freq / 1e9))
            fig.colorbar(im, ax=ax, shrink=0.8, label='dB')
            fig.tight_layout()
            p = os.path.join(out, '%s_%.3fGHz.png' % (name, freq / 1e9))
            fig.savefig(p, dpi=150)
            saved.append(p)

    x, y, flds = read_fd_dump(os.path.join(sim, 'J_cu.h5'))
    X, Y = np.meshgrid(x, y)
    mask = metal_mask(model, X, Y)
    # arrows on a coarser regular grid, only on metal
    step = 0.25
    gx = np.arange(x.min(), x.max(), step)
    gy = np.arange(y.min(), y.max(), step)
    ix = np.clip(np.searchsorted(x, gx), 0, len(x) - 1)
    iy = np.clip(np.searchsorted(y, gy), 0, len(y) - 1)
    IX, IY = np.meshgrid(ix, iy)
    on = mask[IY, IX]
    f0_field = None
    for freq, a in flds:
        J = a[..., :2]
        mag = np.sqrt(np.sum(np.abs(J) ** 2, axis=-1)) * mask
        fig, ax = plt.subplots(figsize=(7.5, 7), num='J', clear=True)
        im = db_map(ax, x, y, mag, mask, '|J| surface current (dB, norm.) @ %.3f GHz' % (freq / 1e9))
        Jt = np.real(J[IY, IX])                    # wt = 0
        s = np.abs(J[IY, IX]).max()
        ax.quiver(x[IX][on], y[IY][on], Jt[..., 0][on] / s, Jt[..., 1][on] / s,
                  color='w', scale=12, width=0.002)
        fig.colorbar(im, ax=ax, shrink=0.8, label='dB')
        fig.tight_layout()
        p = os.path.join(out, 'J_%.3fGHz.png' % (freq / 1e9))
        fig.savefig(p, dpi=150)
        saved.append(p)
        if abs(freq - 24.125e9) < 1e6:
            f0_field = (freq, J)
        pc = patch_currents(sr, x, y, a)
        pcs = getattr(main, '_pcs', {})
        pcs['%.3f' % (freq / 1e9)] = pc
        main._pcs = pcs

    import json
    p = os.path.join(out, 'patch_currents.json')
    with open(p, 'w') as fh:
        json.dump(main._pcs, fh, indent=2)
    saved.append(p)
    for fk, pc in main._pcs.items():
        print('%s GHz  share dB %s  phase err deg (%s) %s' % (
            fk, {k: round(v, 2) for k, v in pc['share_dB'].items()}, pc['rotation_convention'],
            {k: round(v, 1) for k, v in pc['phase_err_deg'].items()}))

    if f0_field is not None:
        freq, J = f0_field
        Jg = J[IY, IX]
        s = np.abs(Jg).max()
        fig, axs = plt.subplots(2, 2, figsize=(10, 10), num='J phases', clear=True)
        for ax, ph in zip(axs.ravel(), (0, 90, 180, 270)):
            Jt = np.real(Jg * np.exp(1j * np.deg2rad(ph)))
            ax.contour(x, y, mask.astype(float), levels=[0.5], colors='0.4', linewidths=0.5)
            ax.quiver(x[IX][on], y[IY][on], Jt[..., 0][on] / s, Jt[..., 1][on] / s,
                      np.hypot(Jt[..., 0][on], Jt[..., 1][on]), cmap='viridis', scale=12,
                      width=0.003)
            ax.set_aspect('equal')
            ax.set_title('J at ωt = %d° (%.3f GHz)' % (ph, freq / 1e9), fontsize=9)
        fig.tight_layout()
        p = os.path.join(out, 'J_phases_f0.png')
        fig.savefig(p, dpi=130)
        saved.append(p)

        from matplotlib.animation import FuncAnimation, PillowWriter
        fig, ax = plt.subplots(figsize=(6, 6), num='J anim', clear=True)
        ax.contour(x, y, mask.astype(float), levels=[0.5], colors='0.4', linewidths=0.5)
        Jt = np.real(Jg)
        q = ax.quiver(x[IX][on], y[IY][on], Jt[..., 0][on] / s, Jt[..., 1][on] / s,
                      color='C3', scale=12, width=0.004)
        ax.set_aspect('equal')
        ttl = ax.set_title('')

        def upd(k):
            ph = k * 15
            Jt = np.real(Jg * np.exp(1j * np.deg2rad(ph)))
            q.set_UVC(Jt[..., 0][on] / s, Jt[..., 1][on] / s)
            ttl.set_text('surface current, ωt = %3d°  (24.125 GHz)' % ph)
            return q, ttl

        anim = FuncAnimation(fig, upd, frames=24, blit=False)
        p = os.path.join(out, 'J_rotation_f0.gif')
        anim.save(p, writer=PillowWriter(fps=8))
        saved.append(p)

    print('\n'.join(saved))
    return saved


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Field maps of a --fields sub-array run')
    ap.add_argument('--feed', choices=['corporate', 'ring'], default='ring')
    ap.add_argument('--L', type=float, default=None)
    ap.add_argument('--zin', type=float, default=None)
    ap.add_argument('--lin', type=float, default=None)
    ap.add_argument('--tag', default='')
    a = ap.parse_args()
    geom = {'L': a.L}
    if a.feed == 'ring':
        geom.update(z_in=a.zin, len_in=a.lin)
    main(a.feed, a.tag, geom)
