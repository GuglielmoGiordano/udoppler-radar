"""Single source of truth for the system-level numbers of the µDoppler radar.

Every number used by ``link_budget.py`` and ``waveform_design.py`` lives here, tagged
with where it comes from, so a reader can trace each design choice back to either a
mission requirement, a datasheet, a regulation, or an explicit assumption:

    [REQ]    mission requirement (docs/requirements_flowdown.md, section 1)
    [DS]     manufacturer datasheet (revision noted)
    [REG]    regulatory limit (EU)
    [PHYS]   physical constant / textbook relation
    [ASSUMP] engineering assumption, to be replaced by simulation or measurement
    [CHOICE] design choice derived in docs/requirements_flowdown.md

Change a number here and re-run the two scripts: all plots and tables follow.
"""

from __future__ import annotations

import math

# ---------------------------------------------------------------------------
# Physics
# ---------------------------------------------------------------------------
C0 = 299_792_458.0           # [PHYS] m/s
K_B = 1.380649e-23           # [PHYS] J/K
T0 = 290.0                   # [PHYS] K, IEEE reference noise temperature

# ---------------------------------------------------------------------------
# Mission requirements  (R-x IDs match docs/requirements_flowdown.md)
# ---------------------------------------------------------------------------
RCS_BODY_DBSM = -20.0        # [REQ R-1] DJI Mavic/Phantom class, sigma = 0.01 m^2 (conservative)
R_DETECT_THRESHOLD = 100.0   # [REQ R-2] m, must detect the body here
R_DETECT_OBJECTIVE = 200.0   # [REQ R-2] m, would like to detect the body here
PD = 0.9                     # [REQ R-2] probability of detection
PFA = 1e-6                   # [REQ R-2] false-alarm probability per range-Doppler cell
RANGE_RES_REQ = 1.0          # [REQ R-3] m, separate drone from nearby clutter / 2 drones
V_RADIAL_MAX = 20.0          # [REQ R-4] m/s, fastest radial speed of a DJI-class drone
V_TIP_MAX = 155.0            # [REQ R-5] m/s, fastest blade-tip speed to capture
                             #   (DJI ~80-90 m/s, 5" FPV props up to ~155 m/s)
UPDATE_RATE_MIN = 4.0        # [REQ R-6] Hz, track update rate
P_DC_MAX_W = 2.5             # [REQ R-8] W, USB 2.0 port budget (5 V x 500 mA)

# ---------------------------------------------------------------------------
# Regulation (EU, Germany)
# ---------------------------------------------------------------------------
F_LOW = 24.05e9              # [REG] ERC/REC 70-03, 24.05-24.25 GHz (also BGT24LTR11 VCO range)
F_HIGH = 24.25e9
EIRP_MAX_DBM = 20.0          # [REG] 100 mW e.i.r.p. (ERC/REC 70-03; verify current BNetzA text)

# ---------------------------------------------------------------------------
# Transceiver: Infineon BGT24LTR11N16, datasheet V1.33 (2026-10-07)
# ---------------------------------------------------------------------------
PT_DBM_TYP = 6.0             # [DS] TX output power typ  (min 2 / max 10 dBm)
PT_DBM_MAX = 10.0            # [DS]
NF_SSB_DB = 10.0             # [DS] SSB noise figure typ at f_IF = 100 kHz (max 18 dB)
CONV_GAIN_DB = 20.0          # [DS] voltage conversion gain typ (15.5 ... 26.5 dB)
IP1DB_DBM = -28.0            # [DS] RX input 1-dB compression, min
IF_ZOUT = 1e3                # [DS] IF output impedance, max, single-ended (ohm)
DIV_RATIO = 16               # [DS] prescaler /16 -> ~1.51 GHz into the ADF4159
I_CC_MA = 45.0               # [DS] supply current typ

# ---------------------------------------------------------------------------
# Receiver noise / losses (assumptions)
# ---------------------------------------------------------------------------
NF_BASEBAND_PENALTY_DB = 1.0  # [ASSUMP] op-amp + filter noise added after the mixer
FLICKER_PENALTY_CW_DB = 6.0   # [ASSUMP] extra NF at kHz IF (CW mode) from mixer 1/f noise;
                              #          the datasheet NF is specified at 100 kHz IF only
L_PROC_DB = 1.5              # [ASSUMP] window (Hann) + straddle loss
L_POL_DB = 1.5               # [ASSUMP] polarisation mismatch to an unknown drone attitude
ATM_DB_PER_KM = 0.2          # [PHYS] one-way, 24 GHz is on the 22.2 GHz water-vapour line wing

# ---------------------------------------------------------------------------
# Antennas (realized gain = directivity - feed/ohmic loss); see antenna/design_notes.md
# ---------------------------------------------------------------------------
LAMBDA0 = C0 / ((F_LOW + F_HIGH) / 2)
ELEMENT_SPACING = 0.6 * LAMBDA0   # [CHOICE] gain vs grating-lobe trade


def array_directivity_dbi(nx: int, ny: int, d: float = ELEMENT_SPACING,
                          taper_db: float = 0.0) -> float:
    """Aperture directivity 4*pi*A/lambda^2 of an nx x ny array (uniform illumination)."""
    area = (nx * d) * (ny * d)
    return 10 * math.log10(4 * math.pi * area / LAMBDA0 ** 2) - taper_db


def array_hpbw_deg(n: int, d: float = ELEMENT_SPACING) -> float:
    """Broadside half-power beamwidth of a uniform n-element line, 0.886*lambda/(n*d)."""
    return math.degrees(0.886 * LAMBDA0 / (n * d))


# [ASSUMP] feed + ohmic loss of a corporate feed on 0.168 mm RO4350B at 24 GHz,
#          to be replaced by the openEMS results (antenna/openems/).
FEED_LOSS_DB = {1: 0.3, 2: 0.7, 4: 1.5, 8: 2.5, 16: 3.5}   # keyed by array side N

ANTENNA_OPTIONS = {   # name: (nx, ny)
    "1x1 patch": (1, 1),
    "2x2": (2, 2),
    "4x4": (4, 4),
    "8x8": (8, 8),
    "16x16": (16, 16),
}


def realized_gain_dbi(nx: int, ny: int) -> float:
    if nx == 1 and ny == 1:
        return 6.5 - FEED_LOSS_DB[1]      # single patch on thin RO4350B ~ 6-7 dBi
    return array_directivity_dbi(nx, ny) - FEED_LOSS_DB[max(nx, ny)]


# Baseline choice (derived in docs/requirements_flowdown.md, D-3 / D-4)
TX_ARRAY = (4, 4)            # [CHOICE] same 4x4 design for Tx and Rx (one array to design/verify)
RX_ARRAY = (4, 4)            # [CHOICE] baseline receive aperture
RX_ARRAY_UPGRADE = (8, 8)    # [CHOICE] upgrade path if more range is needed (Rx only)
TX_BACKOFF_DB = 3.5          # [CHOICE] Tx attenuation so that Pt + Gt(4x4) <= 20 dBm EIRP;
                             #          value set at bring-up from the measured Pt (O-2)

# ---------------------------------------------------------------------------
# Rotor (micro-Doppler) target model - the largest uncertainty in the budget
# ---------------------------------------------------------------------------
ROTOR_REL_DB = -15.0         # [ASSUMP] time-averaged rotor RCS relative to body
                             #          (literature spread ~ -10 ... -20 dB; to be measured)
ROTOR_TIP_SPEED = 85.0       # [ASSUMP] DJI-class 9" props at ~110 rev/s
ROTOR_RATE_HZ = 110.0        # [ASSUMP] rotor revolutions per second (hover)
BLADE_LEN = 0.12             # [ASSUMP] m, blade tip radius (9.4" prop)
N_BLADES = 2                 # [ASSUMP]
N_ROTORS = 4                 # [ASSUMP]
FLASH_PEAK_REL_DB = +10.0    # [ASSUMP] peak RCS of a specular blade flash relative to body
                             #          (flashes are as bright as the body in close-range
                             #          spectrograms; to be measured)

# ---------------------------------------------------------------------------
# Waveform / timing (derived in waveform_design.py, D-5 ... D-9)
# ---------------------------------------------------------------------------
B_SWEEP = F_HIGH - F_LOW     # [CHOICE] use the whole legal band -> 200 MHz
R_MAX_INSTR = 240.0          # [CHOICE] instrumented range (> objective 200 m)
FS_ADC = 2.0e6               # [CHOICE] complex (I and Q) sample rate per channel
BEAT_FRACTION = 0.4          # [CHOICE] f_b,max = 0.4 fs (anti-alias guard)
T_RAMP = B_SWEEP / (BEAT_FRACTION * FS_ADC * C0 / (2 * R_MAX_INSTR))   # s
T_RESET = 100e-6             # [ASSUMP] PLL fly-back + settling between ramps
T_CPI = 32e-3                # [CHOICE] coherent processing interval
N_CPI_NONCOH = 4             # [CHOICE] CPIs integrated non-coherently per detection
FS_CW = 50e3                 # [CHOICE] CW micro-Doppler mode, complex rate after decimation
T_CW_DWELL = 122e-3          # [CHOICE] CW dwell per frame (frame = 4 CPIs + CW = 250 ms)
ADC_BITS_STORED = 16         # 12-bit samples carried in 16-bit words
USB_FS_PRACTICAL_BPS = 8e6   # [ASSUMP] USB 2.0 full-speed bulk, practical (12 Mbit/s raw)
USB_HS_PRACTICAL_BPS = 240e6  # [ASSUMP] USB 2.0 high-speed bulk, practical (480 Mbit/s raw)
ADC_MAX_RATE = {             # [DS] per-ADC max conversion rate at 12 bit
    "STM32G431": 4.0e6,
    "STM32F723": 2.4e6,
}
ADC_VFS = 3.3                # [CHOICE] ADC full scale (V, peak-to-peak)
ADC_BITS = 12

# ---------------------------------------------------------------------------
# Baseband (D-10 ... D-12)
# ---------------------------------------------------------------------------
HPF_FMCW_HZ = 33e3           # [CHOICE] 2nd-order HPF corner = beat of a 10 m target
HPF_CW_HZ = 20.0             # [CHOICE] 1st-order AC coupling in CW mode
LPF_HZ = 900e3               # [CHOICE] anti-alias LPF (complex sampling at 2 MS/s)
G_BB_DB = 34.0               # [CHOICE] baseband voltage gain after the mixer
TX_RX_LEAK_PATH = 0.10       # [ASSUMP] m, electrical length of the Tx->Rx leakage path
IP1DB_BACKOFF_DB = 10.0      # [CHOICE] keep leakage this far below RX IP1dB


def db(x):
    return 10 * math.log10(x)
