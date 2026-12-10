"""Block diagram of the Monte Carlo yield analysis of the 4x4 CP array."""
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from pathlib import Path
fig, ax = plt.subplots(figsize=(15, 7.6)); ax.set_xlim(0, 15); ax.set_ylim(0, 7.6); ax.axis('off')
def box(x, y, w, h, title, body, fs=8.6, dash=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.02,rounding_size=0.08',
                                fill=False, lw=1.4, ec='k', ls='--' if dash else '-'))
    ax.text(x + w / 2, y + h - 0.18, title, ha='center', va='top', fontsize=fs + 0.8, fontweight='bold')
    ax.text(x + w / 2, y + h - 0.55, body, ha='center', va='top', fontsize=fs, linespacing=1.4)
def arr(x0, y0, x1, y1):
    ax.annotate('', xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle='-|>', lw=1.2, color='k', shrinkA=0, shrinkB=0))
ax.text(0.2, 7.35, 'FULL-WAVE INPUTS (openEMS)', fontsize=9, color='0.35', fontweight='bold')
box(0.2, 5.15, 3.2, 2.0, '① Patch sensitivities', '8 single-patch runs\nDk ±0.05, h ±18 µm,\netch ±20 µm, 35 µm Cu\n→ CP shift: −3.25 GHz/Dk,\n−6.25 GHz/mm h, −6.9 GHz/mm etch')
box(0.2, 2.85, 3.2, 1.95, '② Coupled-patch port run', '4 patches + transformers\n→ active impedances Zact\nunder SR excitation\n(≈ 37 Ω, not 50 Ω)')
box(0.2, 0.55, 3.2, 1.95, '③ Full-wave 4×4 (v2b)', 'nominal S11, LHCP/RHCP\nfar field, gain vs f\n= the "truth" the model\nis calibrated to')
box(4.3, 2.4, 3.3, 3.2, '④ Array surrogate model', 'per patch: element response\nshifted by its own Δf\n(embedded element, fitted to v2b)\n\nfeed: ABCD cascade of\nmicrostrip sections\n(Hammerstad–Jensen, Cu loss,\n9° ring-junction excess)\n\n→ S11, AR, LHCP gain(f)')
arr(3.4, 6.15, 4.3, 4.9); arr(3.4, 3.8, 4.3, 3.8); arr(3.4, 1.5, 4.3, 2.8)
box(4.3, 0.15, 3.3, 1.75, '⑤ Delta calibration', 'board = full-wave v2b\n+ (perturbed model\n− nominal model)')
arr(5.95, 2.4, 5.95, 1.9)
box(8.4, 4.0, 3.0, 3.2, '⑥ Monte Carlo, 10 000 boards', 'global per board (Gaussian):\nσ Dk 0.0167, σ h 6 µm,\nσ etch 6.7 µm\n(tolerance = 3σ; stress: 1σ)\n\nlocal, every patch and line:\nσ width 2 µm')
arr(8.4, 5.6, 7.6, 4.6)
ax.text(8.0, 5.25, 'draws', fontsize=7.5, ha='center', rotation=0)
box(8.4, 0.4, 3.0, 3.1, '⑦ Pass / fail per board', 'over the chirp band\n24.05–24.25 GHz, every f:\n\nS11 < −10 dB\nAR < 3 dB\nLHCP gain ≥ spec')
arr(7.6, 1.0, 8.4, 1.6)
box(12.2, 2.0, 2.6, 3.9, '⑧ Yield', 'S11: 100 %\nAR: 99.9 %\nG ≥ 12 dBic: 99.7 %\nG ≥ 13 dBic: 91 %\nG ≥ 14 dBic: 14 %\n\n+ tornado (which\ntolerance dominates:\nDk) and corners')
arr(11.4, 1.95, 12.2, 3.2)
ax.set_title('Fabrication-yield analysis of the 4×4 CP array: full-wave anchored surrogate + Monte Carlo',
             fontsize=11.5, pad=4)
fig.tight_layout()
fig.savefig(Path(__file__).with_name('yield_flow.png'), dpi=180, facecolor='white')
