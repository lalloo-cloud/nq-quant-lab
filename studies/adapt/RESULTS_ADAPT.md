# RESULTS_ADAPT — fixed-share Hedge over 11 experts (NQ daily)

Pre-registration: PREREG_ADAPT.md. Script: `py adapt_test.py` → results_adapt.txt.
Data: Databento ohlcv-1d NQ.v.0 / ES.v.0, 2010-06-07 → 2026-11-26 (5,112 bars each, $0.10).
DEV-truncated: 3,253 aligned days. Zeroed roll days in DEV data: NQ 51, ES 51.
No-lookahead asserts passed: features and rule experts on 25 random days (truncated = full), and the ML 5-day embargo at every monthly retrain.

## DEV 2014-01 → 2022-12 (NQ, 1 contract, $9.50 per contract traded)

| System | Net $ | Ann $ | Vol $ | Sharpe | t | Max DD $ | avg \|expo\| | contracts/yr |
|---|---|---|---|---|---|---|---|---|
| **ADAPTIVE** | 95,574 | 10,341 | 25,986 | **0.40** | **1.21** | −36,786 | 0.58 | 86.8 |
| FROZEN_EQUAL | 83,384 | 9,022 | 25,572 | 0.35 | 1.07 | −42,542 | 0.53 | 95.9 |
| ADAPTIVE_NO_ML | 89,848 | 9,722 | 25,614 | 0.38 | 1.15 | −37,408 | 0.55 | 86.1 |
| ML_ONLY | 19,811 | 2,144 | 31,146 | 0.07 | 0.21 | −75,168 | 0.59 | 98.0 |
| BUY_HOLD | 121,646 | 13,162 | 40,865 | 0.32 | 0.98 | −137,650 | 1.00 | 0.1 |

ADAPTIVE net by year: 2014 +4.1k, 2015 −3.5k, 2016 −11.2k, 2017 +16.4k, 2018 −17.1k, 2019 +17.0k, 2020 +39.6k, 2021 +54.6k, 2022 −4.5k (5/9 positive).
Final weights: every expert ends between 0.082 and 0.098 (uniform = 0.091). COIN_A/B/C final weights are 0.095, 0.098 and 0.087.

## Pass-bar checklist (stop at first failure)

| Stage | Requirement | Result | |
|---|---|---|---|
| a | DEV Sharpe > 0.6, t > 2.5, ≥ 5/9 years positive | Sharpe 0.40, t 1.21, 5/9 | **FAIL → stop** |
| b | Sharpe(ADAPTIVE) > Sharpe(FROZEN_EQUAL) | (0.40 vs 0.35, not evaluated as a stage) | not reached |
| c | mean COIN final weight ≤ 0.109 | (0.093, but see below) | not reached |
| d | beats BUY_HOLD on Sharpe or exposure-scaled DD | — | not reached |
| e | block-permutation p ≤ 0.05 | not run | not reached |
| f | ES replication Sharpe > 0.3 | not run | not reached |
| g | hold-out | **sealed, not opened** | not reached |

**Verdict: NO EDGE. Stopped at stage a. The hold-out (2023-01 → 2026-11) was never loaded into any run.**

## Interpretation
The adaptive layer learned almost nothing. All 11 weights stayed within ±0.01 of uniform for nine years, and the three random-coin experts ended with as much weight as any real expert. With losses defined as clip(0.5 − r/(6s)), a typical day's loss is 0.5 ± a few hundredths. Combined with a decaying η and 1% fixed share, the weights cannot separate. So ADAPTIVE is, in effect, FROZEN_EQUAL with small perturbations. Its 0.40 vs 0.35 Sharpe gap is noise (t ≈ 1.2 for both), and stage c would have "passed" only because nothing was distinguished from anything. The ensemble's lower drawdown than buy-and-hold comes mainly from averaging ~0.55 exposure, and that exposure is mostly long-biased trend experts. ML_ONLY adds nothing (Sharpe 0.07; −$58k in 2022). Under the pre-registered rules this is no edge. Changing the loss scale, η or α now would be tuning on seen DEV results, so it is not done.

## ADAPT v2: loss scale 6σ → 2σ (PREREG_ADAPT_V2.md, a new post-hoc trial, run once) → results_adapt_v2.txt

| System | Net $ | Sharpe | t | Max DD $ | avg \|expo\| |
|---|---|---|---|---|---|
| **ADAPTIVE v2** | 154,456 | **0.60** | **1.81** | −36,534 | 0.69 |
| ADAPTIVE_NO_ML v2 | 132,984 | 0.51 | 1.55 | −40,280 | 0.68 |
| FROZEN_EQUAL | 83,384 | 0.35 | 1.07 | −42,542 | 0.53 |
| BUY_HOLD | 121,646 | 0.32 | 0.98 | −137,650 | 1.00 |

Stage a: **FAIL**. Sharpe 0.60 is not > 0.6, and t 1.81 is far below 2.5 (6/9 years positive). Stopped; the hold-out is still sealed.
The weights now move, but toward noise: at the end of DEV the two largest weights belong to COIN_B (0.117) and COIN_A (0.112).
Their mean final weight, 0.106, sits right at the 0.109 "learner broken" limit. Most of the gain over v1 is 2020 alone (+$75.7k), from tilting toward long and trend experts in a strong bull year, i.e. beta timing.
Per PREREG_ADAPT_V2.md, **the adaptive-ensemble idea is closed. No edge.**

## Disclosed deviations / implementation notes
- Start date moved 2010-06-01 → 2010-06-06 (GLBX.MDP3 availability; API 422). An addendum was appended to PREREG_ADAPT.md before any data was received.
- Not in the prereg (an attempt to add a second addendum was blocked because the prereg says "never edit"), decided before the data was inspected:
  (1) Saturday/Sunday UTC stub bars are dropped, so Monday's bar runs from Friday's close.
  (2) For the permutation (not run), open/high/low are stored relative to the same-day close instead of the previous close.
- The first fetch attempt hung for about 14 minutes and was killed before writing any files. It may or may not have been billed (≤ $0.10).
- scikit-learn 1.9.1 was installed (`py -m pip install scikit-learn`) because it was missing.
