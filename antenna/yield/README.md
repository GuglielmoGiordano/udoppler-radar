# Fabrication-yield analysis

How many boards still meet spec once PCB tolerances (Dk, thickness, etching) are applied
to the frozen 4x4 CP array (v2b).

![Yield analysis flow](yield_flow.png)

1. **Full-wave inputs (openEMS):** single-patch sensitivity runs, the coupled-patch port
   run (active impedances) and the full-wave 4x4 as the nominal reference.
2. **Surrogate model** (`yield_montecarlo.py`): every patch gets its own resonance shift,
   the feed is an ABCD cascade of microstrip sections, and the result is delta-calibrated
   to the full-wave 4x4.
3. **Monte Carlo:** 10 000 boards with global Dk/h/etch variation plus local line-width
   variation, each checked against S11 < −10 dB, AR < 3 dB and LHCP gain ≥ spec over
   24.05–24.25 GHz.

Method details, tolerances and all results: [`results/antenna/yield/README.md`](../../results/antenna/yield/README.md).
`feed_loss_breakdown.py` splits the feed and patch losses behind the gain budget.
Diagram: `python antenna/yield/make_yield_flow.py`.
