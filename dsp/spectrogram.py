"""Short-time Fourier transform helpers for micro-Doppler analysis.

Shared by the synthetic simulator (microdoppler_sim.py) and, in Phase 1,
by the CW-mode I/Q captures streamed from the board over USB. Works on complex I/Q baseband (as produced by an
I/Q transceiver such as the Infineon BGT24LTR11), so the spectrogram spans the
full +/- fs/2 Doppler band.
"""

from __future__ import annotations

import numpy as np
from scipy.signal import stft

SPEED_OF_LIGHT = 299_792_458.0  # m/s


def doppler_to_velocity(freq_hz: np.ndarray, fc_hz: float) -> np.ndarray:
    """Convert a Doppler frequency axis to radial velocity (m/s).

    f_d = 2 v / lambda  ->  v = f_d * lambda / 2 = f_d * c / (2 fc)
    """
    return freq_hz * SPEED_OF_LIGHT / (2.0 * fc_hz)


def compute_spectrogram(
    iq: np.ndarray,
    fs: float,
    win_ms: float = 8.0,
    overlap: float = 0.9,
):
    """Return (f, t, Sxx_db) for a complex I/Q signal.

    f is fftshift-ed so 0 Hz sits in the middle; Sxx_db is in dB, normalized
    to its own peak.
    """
    nperseg = max(16, int(round(win_ms * 1e-3 * fs)))
    noverlap = int(round(nperseg * overlap))
    f, t, Zxx = stft(
        iq,
        fs=fs,
        window="hann",
        nperseg=nperseg,
        noverlap=noverlap,
        return_onesided=False,
        boundary=None,
    )
    f = np.fft.fftshift(f)
    Zxx = np.fft.fftshift(Zxx, axes=0)
    mag = np.abs(Zxx)
    mag /= mag.max() + 1e-12
    Sxx_db = 20.0 * np.log10(mag + 1e-12)
    return f, t, Sxx_db


def plot_spectrogram(f, t, Sxx_db, fc_hz, out_path, dyn_range_db=50.0, title=None):
    """Save a labeled micro-Doppler spectrogram to out_path."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    vmax = 0.0
    vmin = -dyn_range_db
    pcm = ax.pcolormesh(t, f, Sxx_db, cmap="turbo", vmin=vmin, vmax=vmax, shading="auto")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Doppler frequency (Hz)")
    ax.set_title(title or "Micro-Doppler spectrogram")
    cbar = fig.colorbar(pcm, ax=ax, pad=0.12)
    cbar.set_label("Power (dB)")

    # Secondary axis: radial velocity
    sec = ax.secondary_yaxis(
        "right",
        functions=(lambda hz: doppler_to_velocity(hz, fc_hz),
                   lambda v: v * 2.0 * fc_hz / SPEED_OF_LIGHT),
    )
    sec.set_ylabel("Radial velocity (m/s)")

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path
