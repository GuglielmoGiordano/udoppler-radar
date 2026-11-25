"""Synthetic micro-Doppler signature of a small multirotor drone.

Point-scatterer model (after V. C. Chen, *The Micro-Doppler Effect in Radar*):
the airframe gives a single body-Doppler line; each rotating blade is a line of
point scatterers whose range modulates sinusoidally, producing the symmetric
"blade-flash" sidebands (HERM lines) that distinguish a drone from a bird.

Running this produces results/microdoppler_sim.png with no hardware required.
In Phase 1 the same spectrogram pipeline is fed from the board's CW-mode I/Q stream (50 kS/s complex, see docs/requirements_flowdown.md).

Usage:
    python microdoppler_sim.py                 # default DJI-class quad
    python microdoppler_sim.py --f-rot 150 --n-blades 3
"""

from __future__ import annotations

import argparse
import os

import numpy as np

from spectrogram import SPEED_OF_LIGHT, compute_spectrogram, plot_spectrogram


def simulate_drone_return(
    fs: float = 48_000.0,
    duration: float = 1.0,
    fc: float = 24.125e9,
    v_body: float = 2.0,
    f_rot: float = 100.0,
    n_blades: int = 2,
    n_rotors: int = 4,
    blade_len: float = 0.12,
    hub_radius: float = 0.01,
    n_scatterers: int = 24,
    view_angle_deg: float = 15.0,
    body_rcs_weight: float = 2.5,
    blade_weight: float = 3.0,
    snr_db: float = 30.0,
    seed: int | None = 0,
) -> np.ndarray:
    """Return a complex I/Q baseband signal for one drone.

    fc           carrier (24.125 GHz default -> lambda ~ 12.4 mm)
    v_body       radial speed of the airframe (m/s)
    f_rot        rotor rotation rate (Hz); blade-flash rate = n_blades * f_rot
    n_rotors     rotors with slightly jittered speeds (realism)
    blade_len    tip radius (m); tip speed = 2*pi*f_rot*blade_len
    view_angle   elevation/aspect angle between radar boresight and rotor plane
    """
    rng = np.random.default_rng(seed)
    lam = SPEED_OF_LIGHT / fc
    n = int(round(fs * duration))
    t = np.arange(n) / fs
    beta = np.deg2rad(view_angle_deg)

    # Airframe translation -> body Doppler line
    f_body = 2.0 * v_body / lam
    body_phase = 2.0 * np.pi * f_body * t
    iq = body_rcs_weight * np.exp(1j * body_phase)

    r = np.linspace(hub_radius, blade_len, n_scatterers)  # scatterers along blade
    k = 4.0 * np.pi / lam

    for rotor in range(n_rotors):
        # small per-rotor speed spread so sidebands are not perfectly identical
        f_rot_i = f_rot * (1.0 + 0.04 * rng.standard_normal())
        omega = 2.0 * np.pi * f_rot_i
        phi0_rotor = rng.uniform(0, 2 * np.pi)
        for b in range(n_blades):
            theta0 = phi0_rotor + 2.0 * np.pi * b / n_blades
            ang = omega * t[None, :] + theta0           # (1, n)
            dR = r[:, None] * np.cos(ang) * np.cos(beta)  # (n_scat, n)
            blade = np.exp(1j * k * dR).sum(axis=0)
            iq += blade_weight * np.exp(1j * body_phase) * blade / n_scatterers

    # Additive complex white Gaussian noise at the requested SNR
    sig_p = np.mean(np.abs(iq) ** 2)
    noise_p = sig_p / (10 ** (snr_db / 10.0))
    noise = np.sqrt(noise_p / 2.0) * (rng.standard_normal(n) + 1j * rng.standard_normal(n))
    return iq + noise


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fs", type=float, default=48_000.0, help="sample rate (Hz)")
    p.add_argument("--duration", type=float, default=0.6, help="record length (s)")
    p.add_argument("--fc", type=float, default=24.125e9, help="carrier (Hz)")
    p.add_argument("--v-body", type=float, default=2.0, help="airframe radial speed (m/s)")
    p.add_argument("--f-rot", type=float, default=90.0, help="rotor rate (Hz)")
    p.add_argument("--n-blades", type=int, default=2, help="blades per rotor")
    p.add_argument("--n-rotors", type=int, default=2, help="number of rotors")
    p.add_argument("--blade-len", type=float, default=0.12, help="blade tip radius (m)")
    p.add_argument("--snr-db", type=float, default=15.0, help="SNR (dB)")
    p.add_argument("--out", default=None, help="output PNG path")
    args = p.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    out = args.out or os.path.join(here, "..", "results", "microdoppler_sim.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)

    iq = simulate_drone_return(
        fs=args.fs, duration=args.duration, fc=args.fc, v_body=args.v_body,
        f_rot=args.f_rot, n_blades=args.n_blades, n_rotors=args.n_rotors,
        blade_len=args.blade_len, snr_db=args.snr_db,
    )
    f, t, Sxx_db = compute_spectrogram(iq, args.fs, win_ms=4.0, overlap=0.92)

    lam = SPEED_OF_LIGHT / args.fc
    v_tip = 2 * np.pi * args.f_rot * args.blade_len
    title = (
        f"Simulated micro-Doppler  |  {args.fc/1e9:.3f} GHz, "
        f"{args.n_rotors}x{args.n_blades}-blade @ {args.f_rot:.0f} Hz, "
        f"tip {v_tip:.0f} m/s"
    )
    plot_spectrogram(f, t, Sxx_db, args.fc, out, dyn_range_db=50.0, title=title)
    print(f"lambda = {lam*1e3:.2f} mm")
    print(f"body Doppler  = {2*args.v_body/lam:.0f} Hz")
    print(f"blade-flash   = {args.n_blades*args.f_rot:.0f} Hz")
    print(f"max rotor uD  = {2*v_tip/lam:.0f} Hz")
    print(f"saved -> {os.path.normpath(out)}")


if __name__ == "__main__":
    main()
