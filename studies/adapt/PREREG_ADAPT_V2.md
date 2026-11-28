# PREREG_ADAPT_V2 — new trial (post-hoc fix, labelled as such)

Written 2026-11-28 after ADAPT v1 failed stage a (results_adapt.txt). This is a NEW trial, not a rescue of v1.
It is post-hoc: the defect was found by looking at v1's DEV weights. Treat any DEV pass with suspicion, because DEV has now been seen.
The sealed HOLD-OUT (2023-01 → 2026-11, never loaded in v1) and the block permutation (stage e) are the real arbiters.

## Single change vs PREREG_ADAPT.md
Defect found in v1: loss = clip(0.5 − r/(6 s), 0, 1) keeps a typical daily loss within ±0.08 of 0.5, so the weights stayed within ±0.01 of uniform for 9 years.
Fix: loss = clip(0.5 − r/(2 s), 0, 1), so a 1σ day moves the loss by 0.5.

Everything else is byte-for-byte as in PREREG_ADAPT.md: data, roll handling, experts, ML hyper-parameters, η_t = sqrt(8 ln K / t),
α = 0.01, ±0.33 threshold, costs, comparison systems (FROZEN_EQUAL unchanged; ADAPTIVE_NO_ML uses the same new loss), and pass bar a–g.
Stage e runs 500 permutations; stage g (hold-out) runs once, only if a–f pass.

No further versions on this DEV data. If v2 fails, the adaptive-ensemble idea is closed.
