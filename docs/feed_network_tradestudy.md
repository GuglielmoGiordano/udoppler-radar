# Feed network trade study: how the 16 patches get their signal

This document picks the feed network of the 4×4 circularly polarised patch array (the same
design is used for Tx and Rx, D-3 and D-4 in the
[requirements flow-down](requirements_flowdown.md)). Four topologies are compared on
the numbers that matter at 24 GHz on 0.168 mm RO4350B: line loss, realized gain, axial-ratio
bandwidth with fabrication tolerances, beam squint, sidelobes and cross-polarisation, feed
length inside the aperture, and whether the lines can be built at all.

Every number comes from [`antenna/feed/feed_tradestudy.py`](../antenna/feed/feed_tradestudy.py)
(microstrip models in [`antenna/feed/mstrip.py`](../antenna/feed/mstrip.py)); the generated
tables are in [`results/antenna/feed/feed_tradestudy_table.md`](../results/antenna/feed/feed_tradestudy_table.md).
Change an input at the top of the script and re-run it: plots and tables follow.

## Result: D-14

> **D-14 · Corporate (H-tree) feed with 2×2 sequential rotation, built from reactive
> T-junctions.** Each quadrant of the array is a 2×2 cell whose patches are rotated by
> 0°/90°/180°/270° and fed with 0°/90°/180°/270° of extra line. All branches are 50 Ω; each
> T is matched by a 35.4 Ω λ/4 section on its stem, and each patch by an 85 Ω λ/4 section at
> its edge. No Wilkinson resistors. The Rx array is the **mirror image** of the Tx array,
> which flips both the patch hand and the rotation sense, so D-13 (opposite hand) comes for
> free with one layout.

Why, in three numbers:

1. **It is the only option that meets A-1 (AR < 3 dB over 24.05–24.25 GHz).** The tuned
   single patch is circular only over 150 MHz (24.05–24.20 GHz). Sequential rotation cancels
   the element's cross-polarisation, so the array AR stays below **0.3 dB** across the band
   and within ±10° of broadside, against **5.0 dB** at 24.25 GHz for the same array without
   rotation.
2. **It keeps A-1 on real boards.** Dk tolerance (±0.05) and etching (±20 µm) move the patch
   resonance by up to ±1.3 % (±310 MHz), twice the element's AR bandwidth. In 400 simulated
   boards, **100 %** of the rotated arrays still meet AR < 3 dB, against **0 %** without
   rotation (90th-percentile board: 1.3 dB vs 11.5 dB).
3. **It costs almost nothing.** The extra line is 0.05 dB more loss than the plain corporate
   feed (which needs λg/2 offsets of its own, see §4), the gain is the same (**16.1 dBic**
   realized), and there is no beam squint.

**Build chosen (2026-11-27): single layer, 0.168 mm RO4350B (T0 in §11),** with the patch
already tuned in openEMS. The patch match is the edge-feed λ/4 from the openEMS edge-fed
model (94 Ω × 2.24 mm, 0.107 mm wide, close to the 0.10 mm limit; 85 Ω is used in the loss
numbers below, a difference of under 0.01 dB). The air-suspended build is kept as the
documented upgrade path.

**Lower-loss builds (§11).** The same feed can be built in thicker, lower-loss or
multilayer technologies. The best, an air-suspended aperture-coupled patch with the feed
behind the ground (T6a), adds **+0.8 dB** of realized gain (16.9 dBic). Thicker single-layer
RO4350B loses gain, and no build gains more than about 1 dB.

![Topologies](../results/antenna/feed/topologies.png)

---

## 1 · What the feed has to do

| From | Requirement on the feed |
|---|---|
| A-1 | S11 < −10 dB and **AR < 3 dB over 24.05–24.25 GHz** (200 MHz, 0.83 %) |
| A-2, A-3 | ≈ 17 dBi realized gain, Tx and Rx identical |
| A-5, D-13 | CP, Tx and Rx of **opposite** hand |
| A-6 | feed loss ≤ 1.5 dB (link-budget assumption) |
| A-7 | 50 Ω GCPW launch at the BGT24LTR11 pads |
| R-7 | fixed beam at broadside (no scanning, so no squint) |
| C-3 | no VNA: the design must be right by simulation, so tolerance robustness counts more than usual |

## 2 · Options

| | Topology | How CP is made |
|---|---|---|
| **A** | Corporate H-tree, 4 levels of T-junctions, equal paths, all patches in the same orientation | single-feed corner-truncated patch only |
| **B** | Same H-tree to the four 2×2 cells; inside each cell the patches are rotated 0/90/180/270° and fed with 0/90/180/270° of extra line (sequential rotation) | patch + sequential rotation |
| **C** | Hybrid: 1:4 corporate along the array edge, then four end-fed series (comb) columns with taps one λg apart | patch only (a series line cannot add the rotation phases cheaply) |
| **D** | One end-fed series line through all 16 patches | patch only |

Rejected before the numbers:

* **Wilkinson dividers.** A passive feed does not need isolated outputs. At 24 GHz each
  divider adds a resistor (0402 or thin-film) with its pads and parasitics inside 4.3 mm gaps,
  and it dissipates power that a reactive T lets the patches re-radiate (§8).
* **A 90° hybrid (branch-line) per patch for dual-feed CP.** It would make every element
  wideband-CP on its own, but it needs 16 couplers of about 1.9 × 1.9 mm (35/50 Ω arms) in
  the 4.3 mm gaps, roughly 0.3 dB more loss, and its balance depends on the same etch
  tolerances. Sequential rotation gets the same AR at the array level with plain lines.

## 3 · Lines on 0.168 mm RO4350B

![Line width and loss](../results/antenna/feed/line_width_loss.png)

| Z0 (Ω) | width (mm) | λg (mm) | loss (dB/cm) | buildable (≥ 0.10 mm) |
|---:|---:|---:|---:|---|
| 35.4 | 0.617 | 7.18 | 0.325 | yes |
| 50 | 0.368 | 7.34 | 0.327 | yes |
| 70.7 | 0.199 | 7.51 | 0.337 | yes |
| 85 | 0.135 | 7.60 | 0.348 | yes |
| 100 | 0.091 | 7.68 | 0.363 | **no** |

What this sets:

* **The textbook T (50 Ω in, two 100 Ω arms, 70.7 Ω λ/4 transformers) cannot be built.** A
  100 Ω line on 0.168 mm is 0.09 mm wide, under the 0.10 mm track limit of prototype RF
  fabs. So the design rule is the other way round: **50 Ω arms, and a 35.4 Ω λ/4 on the
  stem** that brings the 25 Ω junction back to 50 Ω. The narrowest line in the whole feed is
  then the 85 Ω patch transformer at 0.135 mm.
* **Loss is about 0.33 dB/cm whatever the impedance.** Half of it is copper, and standard ED
  copper roughness (Rq ≈ 2.8 µm against a 0.42 µm skin depth) doubles the copper part. Any
  roughness above ~1 µm gives nearly the same factor, so low-profile foil buys little here.
* **A thicker core would cut the loss**: 0.26 dB/cm on 0.254 mm, 0.20 dB/cm on 0.508 mm.
  For this feed that is about 0.3 dB per antenna at 0.254 mm. It is a separate decision,
  because it also retunes the patch and raises surface-wave coupling between Tx and Rx (A-4).
* **λg(50 Ω) = 7.34 mm ≈ 0.59 λ0**, almost exactly the 0.6 λ0 pitch. That is why series
  feeds fit this array so naturally (option C/D) and why all options have the same
  directivity.

## 4 · Loss and gain

| Option | feed loss (dB) | spread over elements (dB) | directivity (dBi) | realized gain (dBic) | feed line in aperture (mm) |
|---|---:|---:|---:|---:|---:|
| A corporate | 1.77 | 0.16 | 18.7 | **16.1** | 138 |
| **B corporate + SR** | **1.81** | 0.22 | 18.7 | **16.1** | 138 |
| C hybrid series-parallel | 1.45 | 0.81 | 18.7 | **16.4** | 182 |
| D single series line | 2.72 | 5.27 | 18.7 | **15.1** | 174 |

Feed loss = line loss along each path + 0.03 dB per T-junction, 0.02 dB per bend, 0.01 dB per
impedance step + 0.2 dB for the GCPW launch (allowances, to be replaced by openEMS), averaged
over the 16 elements for equal radiated power. Realized gain = directivity − feed loss −
element radiation efficiency (82 %, openEMS single patch).

* **A and B cost the same.** In a corporate H-tree the last T feeds one patch from its top
  edge and the other from its bottom edge. For a corner-truncated patch (180° symmetric) that
  is a 180° rotation, so option A already needs λg/2 of extra line on half the patches. B
  replaces those with 0/λg/4/λg/2/3λg/4 offsets: same metal, +0.05 dB on average.
* **The trunk is about 0.6 dB of it** (18 mm of a ~41 mm path): an H-tree is fed at the
  array centre, so the line from the chip runs 2 pitches (15 mm) into the aperture. Keeping the BGT24LTR11 within 3 mm
  of the array edge is worth more than any choice between A and B.
* **C saves 0.35 dB** (shorter average path), **D loses 1 dB and needs 16 different tap
  couplings** spanning 5.3 dB, each sensitive to the patch's own tolerance.

**Consequence for the link budget.** The baseline used 17.1 dBi (aperture directivity
18.6 dBi − 1.5 dB feed loss) and did not include the patch's 82 % radiation efficiency. With
the numbers above the 4×4 realizes **16.1 dBic**. On the Tx side this is recovered by
lowering the pad from 3.5 to 2.5 dB (EIRP unchanged at 19.6 dBm); on the Rx side it costs
1 dB. Re-running `system/link_budget.py` with those values gives **+1.5 dB margin at 100 m
and 109 m detection range** (was +2.6 dB, 116 m), so R-2 is still met. A-6 (≤ 1.5 dB) is
exceeded by 0.3 dB with these allowances; it should become a realized-gain requirement
(≥ 16 dBic) once the openEMS array model gives the real figure. `params.py` is left unchanged
in this PR until that model exists.

## 5 · Polarisation: the deciding criterion

![Axial ratio](../results/antenna/feed/axial_ratio.png)

**The element alone cannot meet A-1.** The tuned patch (L = 3.124 mm, cut 0.30 mm, openEMS)
has AR < 3 dB from 24.05 to 24.20 GHz. A single-feed patch splits one resonance into two
orthogonal modes 90° apart; that phase condition holds only near the centre, and on a
0.168 mm substrate the modes are sharp (Q ≈ 56 fitted to the openEMS result). Options A, C and
D inherit that: 5 dB AR at 24.25 GHz even on a perfect board.

**Why sequential rotation fixes it.** Rotating a CP radiator by ψ multiplies its co-polar
field by $e^{+j\psi}$ and its cross-polar field by $e^{-j\psi}$ (for the patch's hand). Feeding
it with ψ of extra phase lag cancels the first and doubles the second:

$$
\text{co: } e^{+j\psi}e^{-j\psi} = 1, \qquad
\text{cross: } e^{-j\psi}e^{-j\psi} = e^{-j2\psi} = 1,\,-1,\,1,\,-1 \quad (\psi = 0, 90, 180, 270^\circ)
$$

So the four co-polar fields add and the four cross-polar fields cancel at broadside,
**whatever the patch's own AR is**, as long as the four patches are alike. The residual comes
only from the extra lines being exactly 90° at one frequency (±1.1° phase error at the band
edges, negligible) and from element-to-element scatter.

**Why it matters on real boards.**

![Tolerance yield](../results/antenna/feed/tolerance_yield.png)

The patch resonance moves with Dk (±0.05 → ±0.65 %) and with etching (±20 µm on a 3.124 mm
patch → ±0.64 %). Those shifts are common to the whole board, so they move the element's
150 MHz AR window anywhere within ±310 MHz of the band. Sequential rotation does not care
where the window is; the plain array does.

| Option | AR < 3 dB band (broadside and 10°) | worst AR in band | peak cross-pol @ 24.25 GHz | yield AR < 3 dB | AR, 90th pct board | rotor-blade echo swing, 90th pct, two-way |
|---|---|---:|---:|---:|---:|---:|
| A, C, D | 24.050–24.199 GHz | 5.0 dB | −11.1 dB | **0 %** | 11.5 dB | 23 dB |
| **B** | **24.050–24.250 GHz** | **0.3 dB** | **−23.7 dB** | **100 %** | **1.3 dB** | **2.6 dB** |

**What AR does to this radar.** Co-polar gain is the same for A and B (the cancelled
cross-pol goes into wide-angle lobes, not into the beam). The difference is polarisation
purity, which this design relies on twice:

* **Micro-Doppler classification.** A rotor blade is a linear scatterer. With CP antennas its
  echo is independent of blade angle only if the AR is low: the echo swings by
  2 × AR (dB) as the blade turns. On a 90th-percentile board that is 23 dB for A and 2.6 dB for
  B. A 23 dB modulation at twice the blade angle would print itself on the spectrogram the
  classifier reads.
* **Opposite-hand reception (D-13).** The Rx hand is what selects the odd-bounce body echo over
  even-bounce clutter; with 11 dB AR the two hands are barely distinguished.

What sequential rotation does **not** fix: the resonance shift still lowers co-polar gain at
the worst frequency in band (median −0.3 dB, 10th percentile −1.5 dB, all options). That is
an element issue; a thicker core or a tuning step after the first boards are measured by
radar function is the lever, not the feed.

## 6 · Beam squint

![Beam squint](../results/antenna/feed/beam_squint.png)

Corporate feeds have equal paths, so no squint. An end-fed series column squints by
$\sin\theta = (f/f_0 - 1)\,\lambda_0/d$, which over a 0.83 % band is **±0.4°** against a
±10.6° half-power beam. The usual argument against series feeds does not apply to this
narrow band; it is not what decides the feed.

## 7 · Sidelobes and cross-polarisation off axis

![Patterns at the band edge](../results/antenna/feed/patterns_band_edge.png)

* Uniform illumination gives −13 dB first sidelobes (array factor −11.3 dB, lowered by the
  patch pattern) for every option. No requirement asks for lower: clutter outside the beam
  is handled by range gating and Doppler. A taper would cost ~0.5 dB of directivity, and in
  B it would also break the equal-amplitude condition that cancels the cross-pol, so B stays
  uniform.
* In B the cancelled cross-pol reappears where the 2×2 cells (period 2 × 0.6 λ0 = 1.2 λ0)
  form grating lobes: around θ ≈ 55–70°, at −24 dB, outside the field of view. In A the
  cross-pol sits in the main beam at −11 dB.

## 8 · Layout, spurious radiation, manufacturability

**Space.** At 7.45 mm pitch the gap between patches is 4.3 mm, and the free square at the
centre of each 2×2 cell is 4.3 × 4.3 mm. The pinwheel arrangement in the figure (every patch
fed from the edge that faces the cell centre) keeps the whole cell network inside that square
and the corridors. The phase offsets are split across the two levels of the cell:

| | bottom-left | top-left | top-right | bottom-right |
|---|---|---|---|---|
| rotation / phase lag | 0° | 90° | 180° | 270° |
| line added on the cell T (left/right column) | — | — | λg/2 | λg/2 |
| line added on the column T | — | λg/4 | — | λg/4 |

That is λg = 7.3 mm of extra line per cell, folded as one meander on the right-hand branch of
the cell T and one on a branch of each column T.

**Spurious feed radiation.** A and B put 138 mm of line inside the aperture, C 182 mm. On
a 0.168 mm substrate (k0·h = 0.085) line radiation is small, and the discontinuities
(T-junctions, meander bends) radiate most of it; both are counted only as allowances here.
B's meanders sit close to the patches' fed edges and are the first thing to check in the
openEMS array model.

**Input match.** Reflections from the four patches of a cell return to the cell T with
round-trip phases 0/180/360/540°, so they cancel pairwise at the array input. The input S11 is
therefore better than the patch S11 over the whole band. With reactive Ts the cancelled power
is not dissipated: it goes back to the patches and is mostly re-radiated. With the patch at
S11 < −10 dB that is under 10 % of the power.

**Fabrication.** The narrowest line is 0.135 mm (85 Ω), the widest 0.62 mm (35.4 Ω). With
±20 µm etching, the 50 Ω line ranges 48–52 Ω and the 85 Ω line 80–91 Ω, which the input
match tolerates. Check the chosen fab's current RO4350B capability (0.168 mm core, hybrid
stack with FR4, minimum track/gap, etch tolerance) before the layout; the design only needs
0.13 mm tracks.

## 9 · Decision matrix

| Criterion | weight | A corporate | **B corporate + SR** | C hybrid | D series |
|---|---|---|---|---|---|
| A-1 AR over the band, with tolerances | must | ✗ (0 %) | **✓ (100 %)** | ✗ | ✗ |
| realized gain | high | 16.1 | **16.1** | 16.4 | 15.1 |
| beam squint | medium | 0 | **0** | 0.4° | 0.4° |
| amplitude control / tolerance of taps | medium | good | **good** | taps per element | poor (16 taps, 5 dB spread) |
| layout complexity | medium | simple | **meanders in cell centre** | simple | simple |
| one layout for Tx and Rx (D-13) | high | ✓ (mirror) | **✓ (mirror)** | ✓ | ✓ |
| portfolio value | low | standard | **SR is a recognised CP technique, shown with numbers** | common in commercial 24 GHz modules (LP) | — |

## 10 · What the openEMS array model must confirm (O-5)

1. Loss of a 35.4 Ω-stem T-junction and of a mitred meander bend at 24 GHz (replace the
   0.03 / 0.02 dB allowances), and the GCPW launch.
2. The 2×2 SR cell with real patches: AR vs frequency and angle, with mutual coupling (the
   array-factor model above assumes none and uses the same pattern for both linear components).
3. Edge impedance of the CP patch and the 85 Ω λ/4 match (edge-feed model, PR #1).
4. Coupling of the cell meanders to the patches' radiating edges.
5. Tx–Rx isolation of two mirrored arrays side by side (A-4, ≥ 40 dB).

## 11 · Can a more complex feed cut the loss?

The D-14 feed loses 1.8 dB between the chip pad and the patches. To see how much of that a
more elaborate build can recover, the same topology (corporate H-tree with 2×2 sequential
rotation, so the AR result of §5 holds in every case) was evaluated in ten other line
technologies, laminates and stack-ups:
[`antenna/feed/low_loss_options.py`](../antenna/feed/low_loss_options.py), table in
[`results/antenna/feed/low_loss_table.md`](../results/antenna/feed/low_loss_table.md).
The comparison is on **realized gain**, not on line loss. Moving to a thicker or
lower-loss substrate moves the losses somewhere else (feed radiation, surface waves, slots),
so line loss alone gives the wrong answer.

![Low-loss options](../results/antenna/feed/low_loss_options.png)

| | Build | feed loss (dB) | patch efficiency | realized gain (dBic) | vs D-14 baseline | board cost (×) | what it takes |
|---|---|---:|---:|---:|---:|---:|---|
| T0 | **baseline**: microstrip on 0.168 mm RO4350B, feed and patches on one layer | 1.81 | 82 % | **16.1** | — | 1 | any RF fab, 2-layer Rogers zone |
| T1 | same, low-profile copper | 1.78 | 82 % | 16.1 | 0.0 | 1.1 | roughness is already saturated at 24 GHz |
| T2 | one layer, 0.254 mm RO4350B | 1.85 | 82 % | 16.0 | 0.0 | 1 | line loss −0.3 dB, feed radiation +0.3 dB |
| T3 | one layer, 0.508 mm RO4350B | 3.29 | 75 % | 14.2 | **−1.9** | 1 | the feed becomes an antenna; surface waves |
| T4 | one layer, 0.254 mm RO3003 | 1.40 | 86 % | 16.7 | +0.6 | 1.6 | PTFE processing, fewer fabs |
| T5a | probe-fed: the tuned 0.168 mm patch, feed on the back behind the ground | 1.55 | 82 % | 16.3 | +0.3 | 1.8 | 3–4 Cu layers, 16 blind vias, chip on the back |
| T5 | aperture-coupled: patches 0.508 mm RO4350B, feed 0.168 mm on the back | 1.60 | 75 % | 15.9 | −0.2 | 2 | surface waves eat the gain |
| T6 | aperture-coupled, all RO3003 (0.508 / 0.254 mm) | 1.40 | 79 % | 16.3 | +0.3 | 3 | multilayer PTFE |
| **T6a** | **aperture-coupled: patches on a thin carrier 0.6 mm above the ground (air), feed 0.168 mm RO4350B on the back** | 1.60 | **95 %** | **16.9** | **+0.8** | 2.3 | second thin PCB on spacers; new element design |
| T7 | aperture-coupled, SIW feed in 0.508 mm RO3003 | 1.30 | 79 % | 16.4 | +0.4 | 3.2 | ~600 vias; SIW is 4.8 mm wide, only fits behind the patches |
| T8 | suspended (air) stripline in a machined housing | 0.85 | 75 % | 16.6 | +0.6 | 4 | CNC housing, not a PCB build |

What the numbers say:

* **Thicker RO4350B on one layer does not help.** Line loss falls (0.33 → 0.19 dB/cm), but
  feed discontinuities radiate roughly as (k0·h)², and surface waves take 23 % of the patch
  power at 0.508 mm. At 0.508 mm the array *loses* 1.9 dB.
* **Low-profile copper does nothing.** The skin depth is 0.42 µm, so any foil with Rq above
  ~0.5 µm already doubles the copper loss.
* **Lower-loss lines (RO3003, SIW, air stripline) only move the loss.** Suspended stripline
  cuts the line loss from 1.4 to 0.15 dB, but the transitions and slots take back half of
  that. Also, the patch has to sit on a separate substrate, where surface waves cost what was
  saved.
* **What actually helps is the element.** The single biggest loss after the lines is the
  patch itself (82 %: copper and dielectric loss on a thin substrate plus surface waves). An
  **air-suspended, aperture-coupled patch (T6a)** removes both and moves the feed behind the
  ground, where it no longer radiates into the beam and the trunk shrinks from 18 mm to 3 mm:
  **+0.8 dB realized gain**. Its other gains count as much: no surface waves (better Tx–Rx
  isolation, A-4), no Dk tolerance (the resonance is set by etched size and the gap), and a
  ~6× wider patch bandwidth, so the −1.5 dB gain dip from tolerances (§5) goes away.
* **The ceiling is about 1 dB.** Only the Rx side counts in the link (on Tx the pad absorbs
  any extra gain under the EIRP limit), so the best build adds +0.8 dB of margin. That makes
  the range 109 → 114 m. For comparison, the 8×8 Rx upgrade (D-4) adds about +5 dB.

**Decision (2026-11-27): T0, the single-layer 0.168 mm RO4350B build.** It uses the patch
already tuned in openEMS, the simplest board and the standard process. T6a stays the
documented upgrade path if a later revision needs the last dB or more Tx–Rx isolation.

The case for T6a, for reference: if the goal is the antenna showcase *and* the last dB, go to **T6a**:
the same D-14 feed (corporate + sequential rotation) on 0.168 mm RO4350B, moved to the back
of the ground plane, slot-coupled to air-suspended patches. It stays on RO4350B (standard
process). It adds a second thin board on spacers, and the element has to be redesigned in
openEMS (aperture-coupled, air-loaded, about 5.5 mm patches at the 7.45 mm pitch, so mutual
coupling must be checked). If simplicity matters more, **T0** (the current D-14) is within
1 dB and uses the patch already tuned. **T4** (RO3003 on one layer) is the middle way, +0.6 dB
for a PTFE board. The models here are closed-form with stated allowances; the openEMS model
of one SR cell in the chosen build is what confirms them.

## Assumptions

| | Value | Tag |
|---|---|---|
| Substrate | RO4350B, Dk 3.66, Df 0.0037, 0.168 mm | [DS] |
| Copper | 35 µm finished, Rq 2.8 µm (standard ED), Groiss roughness model | [ASSUMP] |
| Track limit | ≥ 0.10 mm, etch ±20 µm, Dk ±0.05 | [ASSUMP] / [DS] |
| Element | L 3.124 mm, cut 0.30 mm, AR < 3 dB 24.05–24.20 GHz, D 7.45 dBi, η 82 % | openEMS, PR #1 |
| Element model | two Lorentzian modes, Q = 56 fitted to the AR band; cos^1.78 θ pattern | [ASSUMP] |
| Discontinuities | 0.03 dB per T, 0.02 dB per bend, 0.01 dB per step, 0.2 dB launch | [ASSUMP] |
| Geometry | pitch 0.6 λ0 = 7.45 mm; trunk 2 pitches + 3 mm (A, B); 3 mm (C, D) | [CHOICE] |
| Per-element scatter (Monte Carlo) | size and cut σ 5 µm, amplitude σ 0.25 dB, phase σ 3° | [ASSUMP] |
| §11 transitions | slot 0.15 dB, via/layer 0.10 dB, probe 0.10 dB, SIW 0.20 dB, suspended stripline 0.30 dB | [ASSUMP] |
| §11 patch losses | Q factors (conductor ∝ h, dielectric = Df, radiation ∝ h/√Dk) calibrated to the openEMS 82 %; Jackson surface-wave efficiency; air patch × 0.95 for carrier/spacers | [ASSUMP] |
| §11 RO3003 | Dk 3.00, Df 0.0010, Rq 1 µm | [DS] / [ASSUMP] |
