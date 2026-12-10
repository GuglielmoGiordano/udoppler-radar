# -*- coding: utf-8 -*-
"""Result classes: one class per antenna figure of merit.

Each class is built from openEMS objects with a ``from_*`` constructor, but holds
plain numpy arrays, so it can also be built from other solvers (CST/FEKO export)
or from measurements and compared on the same plot.

    S11Result         port match: S11, Zin, -10 dB band, Smith chart, Touchstone
    AxialRatioResult  broadside AR and RHCP/LHCP/realized gain vs frequency
    PatternResult     gain cuts (total / RHCP / LHCP) at one frequency, HPBW, XPD

Every class has ``summary()`` (dict of key numbers) and ``plot(ax=None)``.
"""
import numpy as np
import matplotlib.pyplot as plt

ISM_BAND = (24.00e9, 24.25e9)


# -----------------------------------------------------------------------------
# small shared helpers
# -----------------------------------------------------------------------------
def band_edges(f, mask):
    """(f_low, f_high) of the widest contiguous run where ``mask`` is True."""
    if not np.any(mask):
        return None
    idx = np.flatnonzero(mask)
    runs = np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1)
    best = max(runs, key=len)
    return float(f[best[0]]), float(f[best[-1]])


def circular_components(e_theta, e_phi):
    """RHCP / LHCP far-field components (IEEE definition, e^{+jωt}).

    û_R = (θ̂ − jφ̂)/√2, û_L = (θ̂ + jφ̂)/√2 for an outgoing wave (r̂ = θ̂ × φ̂).
    Same as openEMS' E_cprh / E_cplh up to an e^{±jφ} phase factor.
    """
    e_r = (e_theta + 1j * e_phi) / np.sqrt(2)
    e_l = (e_theta - 1j * e_phi) / np.sqrt(2)
    return e_r, e_l


def axial_ratio_db(e_theta, e_phi):
    """Axial ratio (dB, >= 0) of the polarization ellipse."""
    e_r, e_l = circular_components(e_theta, e_phi)
    r, l = np.abs(e_r), np.abs(e_l)
    return 20 * np.log10((r + l) / np.maximum(np.abs(r - l), 1e-30))


def db10(x):
    return 10 * np.log10(np.maximum(np.asarray(x, dtype=float), 1e-30))


def shade_band(ax, band=ISM_BAND, label='ISM 24.00–24.25 GHz'):
    ax.axvspan(band[0] / 1e9, band[1] / 1e9, color='C2', alpha=0.15, label=label)


def _ax(ax, **fig_kw):
    if ax is None:
        _, ax = plt.subplots(**fig_kw)
    return ax


# -----------------------------------------------------------------------------
# S11 / input impedance
# -----------------------------------------------------------------------------
class S11Result:
    """Reflection coefficient and input impedance of a one-port antenna."""

    def __init__(self, f, s11, z0=50.0, p_inc=None, p_acc=None):
        self.f = np.asarray(f, dtype=float)
        self.s11 = np.asarray(s11, dtype=complex)
        self.z0 = z0
        self.p_inc = None if p_inc is None else np.real(p_inc)   # W, for gain calc
        self.p_acc = None if p_acc is None else np.real(p_acc)

    @classmethod
    def from_port(cls, port, sim_path, f):
        """Post-process an openEMS (lumped) port at frequencies ``f``."""
        port.CalcPort(sim_path, f)
        return cls(f, port.uf_ref / port.uf_inc, z0=port.R,
                   p_inc=port.P_inc, p_acc=port.P_acc)

    # derived quantities ---------------------------------------------------------
    @property
    def s11_db(self):
        return 20 * np.log10(np.abs(self.s11))

    @property
    def zin(self):
        return self.z0 * (1 + self.s11) / (1 - self.s11)

    @property
    def vswr(self):
        g = np.abs(self.s11)
        return (1 + g) / (1 - g)

    def at(self, f, quantity='s11_db'):
        """Interpolate any real quantity (or Re/Im of Zin) at frequency f."""
        if quantity == 'zin':
            z = self.zin
            return np.interp(f, self.f, z.real) + 1j * np.interp(f, self.f, z.imag)
        return np.interp(f, self.f, getattr(self, quantity))

    def bandwidth(self, level_db=-10.0):
        return band_edges(self.f, self.s11_db < level_db)

    def summary(self, f0=24.125e9):
        i = int(np.argmin(self.s11_db))
        bw = self.bandwidth()
        z = self.at(f0, 'zin')
        out = {'f_min_S11_GHz': self.f[i] / 1e9,
               'S11_min_dB': float(self.s11_db[i]),
               'BW_S11_-10dB_GHz': None if bw is None else [b / 1e9 for b in bw],
               'Zin_at_F0_ohm': [float(z.real), float(z.imag)]}
        for fk in (ISM_BAND[0], f0, ISM_BAND[1]):
            out['S11_dB_at_%.3fGHz' % (fk / 1e9)] = float(self.at(fk))
        return out

    # output -----------------------------------------------------------------------
    def to_touchstone(self, path, comment='openEMS FDTD'):
        with open(path, 'w') as fh:
            fh.write('! %s\n# Hz S RI R %g\n' % (comment, self.z0))
            for fi, si in zip(self.f, self.s11):
                fh.write('%.6e %.9e %.9e\n' % (fi, si.real, si.imag))

    def plot(self, ax=None, label='$|S_{11}|$', title=None, **kw):
        ax = _ax(ax, figsize=(7, 4.5), num='S11', clear=True)
        if not ax.get_legend_handles_labels()[1]:   # first curve: draw band & limit
            shade_band(ax)
            ax.axhline(-10, color='C3', ls='--', lw=1, label='−10 dB')
        ax.plot(self.f / 1e9, self.s11_db, lw=kw.pop('lw', 2), label=label, **kw)
        ax.set_xlabel('Frequency (GHz)')
        ax.set_ylabel('$|S_{11}|$ (dB)')
        if title:
            ax.set_title(title)
        ax.grid(True, alpha=0.4)
        ax.set_xmargin(0)
        ax.legend()
        return ax

    def plot_zin(self, ax=None):
        ax = _ax(ax, figsize=(7, 4.5), num='Zin', clear=True)
        shade_band(ax)
        z = self.zin
        ax.plot(self.f / 1e9, z.real, 'k-', lw=2, label=r'$\Re\{Z_{in}\}$')
        ax.plot(self.f / 1e9, z.imag, 'C3--', lw=2, label=r'$\Im\{Z_{in}\}$')
        ax.axhline(self.z0, color='0.5', lw=0.8)
        ax.set_xlabel('Frequency (GHz)')
        ax.set_ylabel('Z (Ω)')
        ax.set_title('Input impedance')
        ax.grid(True, alpha=0.4)
        ax.set_xmargin(0)
        ax.legend()
        return ax

    def plot_smith(self, ax=None, band=ISM_BAND):
        ax = _ax(ax, figsize=(5, 5), num='Smith', clear=True)
        t = np.linspace(0, 2 * np.pi, 400)
        for r in [0, 0.2, 0.5, 1, 2, 5]:            # constant-resistance circles
            ax.plot(r / (1 + r) + np.cos(t) / (1 + r), np.sin(t) / (1 + r),
                    color='0.8', lw=0.6)
        for x in [0.2, 0.5, 1, 2, 5]:               # constant-reactance arcs
            for sx in (x, -x):
                z = 1 + 1j / sx + np.exp(1j * t) / abs(sx)
                z[np.abs(z) > 1.0001] = np.nan
                ax.plot(z.real, z.imag, color='0.8', lw=0.6)
        ax.axhline(0, color='0.8', lw=0.6)
        ax.plot(self.s11.real, self.s11.imag, 'k-', lw=1.5)
        m = (self.f >= band[0]) & (self.f <= band[1])
        ax.plot(self.s11.real[m], self.s11.imag[m], 'C2-', lw=3, label='ISM band')
        ax.set_xlim(-1.05, 1.05)
        ax.set_ylim(-1.05, 1.05)
        ax.set_aspect('equal')
        ax.axis('off')
        ax.legend(loc='lower left', fontsize=8)
        ax.set_title('$S_{11}$ (Z0 = %g Ω)' % self.z0)
        return ax


# -----------------------------------------------------------------------------
# Axial ratio and CP gain vs frequency (one direction, default broadside)
# -----------------------------------------------------------------------------
class AxialRatioResult:
    """Polarization vs frequency in one direction (default θ = 0°)."""

    def __init__(self, f, e_theta, e_phi, directivity, p_rad, p_acc, p_inc,
                 theta=0.0, phi=0.0):
        self.f = np.asarray(f, dtype=float)
        self.e_theta = np.asarray(e_theta, dtype=complex)
        self.e_phi = np.asarray(e_phi, dtype=complex)
        self.directivity = np.asarray(directivity, dtype=float)  # in this direction
        self.p_rad = np.asarray(p_rad, dtype=float)
        self.p_acc = np.asarray(p_acc, dtype=float)
        self.p_inc = np.asarray(p_inc, dtype=float)
        self.theta, self.phi = theta, phi

    @classmethod
    def from_nf2ff(cls, nf2ff, sim_path, f, s11_result, theta=0.0, phi=0.0):
        """Far field in a single direction at all ``f`` (Dmax = D in that direction,
        because it is the only sampled point). Needs the port powers from S11."""
        ff = nf2ff.CalcNF2FF(sim_path, f, [theta], [phi], read_cached=False,
                             outfile='nf2ff_ar_t%g_p%g.h5' % (theta, phi))
        et = np.array([e[0, 0] for e in ff.E_theta])
        ep = np.array([e[0, 0] for e in ff.E_phi])
        p_acc = np.interp(f, s11_result.f, s11_result.p_acc)
        p_inc = np.interp(f, s11_result.f, s11_result.p_inc)
        return cls(f, et, ep, ff.Dmax, ff.Prad, p_acc, p_inc, theta, phi)

    @property
    def ar_db(self):
        return axial_ratio_db(self.e_theta, self.e_phi)

    @property
    def efficiency(self):
        """Radiation efficiency Prad / Paccepted (mismatch excluded)."""
        return self.p_rad / self.p_acc

    def _component_gain(self, which):
        e_r, e_l = circular_components(self.e_theta, self.e_phi)
        e = e_r if which == 'R' else e_l
        e2 = np.abs(self.e_theta) ** 2 + np.abs(self.e_phi) ** 2
        return self.directivity * np.abs(e) ** 2 / e2 * self.efficiency

    @property
    def gain_rhcp_dbic(self):
        return db10(self._component_gain('R'))

    @property
    def gain_lhcp_dbic(self):
        return db10(self._component_gain('L'))

    @property
    def realized_gain_dbi(self):
        """Total realized gain (includes mismatch): D · Prad / Pincident."""
        return db10(self.directivity * self.p_rad / self.p_inc)

    def sense(self, f0=24.125e9):
        r = np.interp(f0, self.f, self.gain_rhcp_dbic)
        l = np.interp(f0, self.f, self.gain_lhcp_dbic)
        return 'RHCP' if r > l else 'LHCP'

    def summary(self, f0=24.125e9):
        ar = self.ar_db
        i = int(np.argmin(ar))
        bw = band_edges(self.f, ar < 3)
        return {'polarization_sense': self.sense(f0),
                'AR_min_dB': float(ar[i]),
                'f_AR_min_GHz': self.f[i] / 1e9,
                'AR_at_F0_dB': float(np.interp(f0, self.f, ar)),
                'BW_AR_3dB_GHz': None if bw is None else [b / 1e9 for b in bw],
                'radiation_efficiency_at_F0': float(np.interp(f0, self.f, self.efficiency))}

    def plot(self, ax=None, label='AR', **kw):
        ax = _ax(ax, figsize=(7, 4), num='Axial ratio', clear=True)
        if not ax.get_legend_handles_labels()[1]:
            shade_band(ax)
            ax.axhline(3, color='C3', ls='--', lw=1, label='3 dB')
        ax.plot(self.f / 1e9, self.ar_db, marker='o', ms=3, lw=kw.pop('lw', 2),
                label=label, **kw)
        ax.set_ylim(0, 15)
        ax.set_xlabel('Frequency (GHz)')
        ax.set_ylabel('Axial ratio (dB)')
        ax.set_title('Axial ratio at θ = %g°, φ = %g°' % (self.theta, self.phi))
        ax.grid(True, alpha=0.4)
        ax.legend()
        return ax

    def plot_gain(self, ax=None):
        ax = _ax(ax, figsize=(7, 4), num='CP gain', clear=True)
        shade_band(ax)
        ax.plot(self.f / 1e9, self.gain_rhcp_dbic, 'C0-', lw=2, label='RHCP gain (dBic)')
        ax.plot(self.f / 1e9, self.gain_lhcp_dbic, 'C1--', lw=2, label='LHCP gain (dBic)')
        ax.plot(self.f / 1e9, self.realized_gain_dbi, 'k:', lw=1.5,
                label='realized gain, total (dBi)')
        lo = min(self.gain_rhcp_dbic.min(), self.gain_lhcp_dbic.min())
        ax.set_ylim(bottom=max(-20, lo - 2))
        ax.set_xlabel('Frequency (GHz)')
        ax.set_ylabel('Gain (dB)')
        ax.grid(True, alpha=0.4)
        ax.set_xmargin(0)
        ax.legend(fontsize=8)
        return ax


# -----------------------------------------------------------------------------
# Radiation pattern cuts at one frequency
# -----------------------------------------------------------------------------
class PatternResult:
    """Gain pattern cuts G(θ) for a few φ planes at one frequency."""

    def __init__(self, freq, theta, phi, e_theta, e_phi, dmax, efficiency):
        self.freq = float(freq)
        self.theta = np.asarray(theta, dtype=float)      # deg
        self.phi = np.asarray(phi, dtype=float)          # deg
        self.e_theta = np.asarray(e_theta, dtype=complex)  # (n_theta, n_phi)
        self.e_phi = np.asarray(e_phi, dtype=complex)
        self.dmax = float(dmax)
        self.efficiency = float(efficiency)

    @classmethod
    def from_nf2ff(cls, nf2ff, sim_path, freq, s11_result,
                   theta=np.arange(-180.0, 181.0, 1.0), phi=(0.0, 90.0)):
        ff = nf2ff.CalcNF2FF(sim_path, freq, theta, list(phi), read_cached=False,
                             outfile='nf2ff_pattern_%.4fGHz.h5' % (freq / 1e9))
        eff = float(ff.Prad[0]) / float(np.interp(freq, s11_result.f, s11_result.p_acc))
        return cls(freq, theta, phi, ff.E_theta[0], ff.E_phi[0], ff.Dmax[0], eff)

    @property
    def _e2(self):
        return np.abs(self.e_theta) ** 2 + np.abs(self.e_phi) ** 2

    @property
    def gain(self):
        """Linear IEEE gain (mismatch excluded), shape (n_theta, n_phi)."""
        e2 = self._e2
        return self.dmax * e2 / e2.max() * self.efficiency

    @property
    def gain_rhcp(self):
        e_r, _ = circular_components(self.e_theta, self.e_phi)
        return self.gain * np.abs(e_r) ** 2 / self._e2

    @property
    def gain_lhcp(self):
        _, e_l = circular_components(self.e_theta, self.e_phi)
        return self.gain * np.abs(e_l) ** 2 / self._e2

    def hpbw(self, k):
        """−3 dB beamwidth (deg) of cut k, main lobe in |θ| <= 90°."""
        cut = db10(self.gain[:, k] / self.gain[:, k].max())
        main = np.abs(self.theta) <= 90
        hp = self.theta[main][cut[main] >= -3]
        return float(hp.max() - hp.min()) if len(hp) else None

    def summary(self):
        i0 = int(np.argmin(np.abs(self.theta)))
        gr, gl = self.gain_rhcp[i0, 0], self.gain_lhcp[i0, 0]
        out = {'directivity_dBi': float(db10(self.dmax)),
               'gain_dBi': float(db10(self.gain.max())),
               'co_pol_gain_broadside_dBic': float(db10(max(gr, gl))),
               'XPD_broadside_dB': float(abs(db10(gr) - db10(gl)))}
        for k, p in enumerate(self.phi):
            out['HPBW_phi%g_deg' % p] = self.hpbw(k)
        return out

    def plot(self, axes=None):
        if axes is None:
            _, axes = plt.subplots(1, len(self.phi), figsize=(6 * len(self.phi), 4.5),
                                   num='Pattern', clear=True, sharey=True)
        axes = np.atleast_1d(axes)
        top = np.ceil(db10(self.gain.max())) + 2
        for k, ax in enumerate(axes):
            ax.plot(self.theta, db10(self.gain[:, k]), 'k-', lw=2, label='total (dBi)')
            ax.plot(self.theta, db10(self.gain_rhcp[:, k]), 'C0-', lw=1.5, label='RHCP (dBic)')
            ax.plot(self.theta, db10(self.gain_lhcp[:, k]), 'C1--', lw=1.5, label='LHCP (dBic)')
            ax.set_xlabel('θ (deg)')
            ax.set_title('φ = %g° cut @ %.3f GHz' % (self.phi[k], self.freq / 1e9))
            ax.set_xlim(self.theta.min(), self.theta.max())
            ax.set_xticks(np.arange(-180, 181, 45))
            ax.set_ylim(-30, top)
            ax.grid(True, alpha=0.4)
        axes[0].set_ylabel('Gain (dB)')
        axes[0].legend(loc='lower center', fontsize=8)
        return axes
