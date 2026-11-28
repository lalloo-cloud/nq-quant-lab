# RESULTS_EMA — EMA(200) touch study

Pre-registration: PREREG_EMA.md. Full output: results_ema.txt. Events: ema_events.csv. Plots: ema_plots\.
Data: NQ/ES 1m, 2015-01-01 .. 2026-11-24, all sessions, additive back-adjustment: **47 rolls** in each instrument.
Bars (NQ): 5m 838,396 · 15m 279,640 · 60m 70,491. All numbers below are DEV (2015-01 .. 2023-11). Hold-out untouched.
Lookahead assertions (truncation + perturbation on sampled events) passed for every instrument/timeframe.

## Round 0 — event study (NQ, EMA200 vs placebos)

| tf | line | events | ambiguous | P(BOUNCE) [95% CI] | P(BREAK) | P(NONE) |
|---|---|---|---|---|---|---|
| 5m | **200** | 5119 | 126 | **0.510** [0.496, 0.523] | 0.486 | 0.005 |
| 5m | placebos 150/175/225/250 | 4658–5711 | 115–151 | 0.506–0.513 | 0.482–0.490 | ~0.004 |
| 15m | **200** | 1766 | 74 | **0.505** [0.482, 0.529] | 0.481 | 0.014 |
| 15m | placebos | 1603–2014 | 56–78 | 0.496–0.517 | 0.478–0.490 | 0.004–0.016 |
| 60m | **200** | 465 | 15 | **0.480** [0.434, 0.526] | 0.520 | 0.000 |
| 60m | placebos | 431–522 | 13–23 | 0.449–0.510 | 0.490–0.551 | 0.000 |

Permutation test (P_B(200) − mean placebo P_B, 5000 shuffles, Bonferroni ×3):

| | 5m | 15m | 60m |
|---|---|---|---|
| NQ diff / p_bonf | +0.0006 / 1.00 | −0.0023 / 1.00 | +0.0019 / 1.00 |
| ES diff / p_bonf | −0.0039 / 1.00 | +0.0065 / 1.00 | −0.0249 / 1.00 |

Event-time path (mean signed move, ATR) at +24 bars, EMA200 minus placebo avg: NQ 5m +0.03 (se 0.07), 15m −0.14 (se 0.14), 60m −0.08 (se 0.21). ES: +0.01, +0.02, +0.02. No separation at any horizon (ema_plots\ema_path_*.png).

Feature bins (NQ 5m, EMA200 vs pooled placebos, P(BOUNCE)); **0 of 31 bins flagged** (threshold p < 0.05/31); also 0 flagged on 15m, 60m and all ES tables:

| feature | T1 / low | T3 / high | placebo T1 / T3 |
|---|---|---|---|
| approach_speed | 0.647 | 0.398 | 0.647 / 0.390 |
| body_frac (touch bar) | 0.722 | 0.321 | 0.719 / 0.317 |
| wick_toward | 0.321 | 0.729 | 0.317 / 0.719 |
| vol_ratio | 0.552 | 0.457 | 0.555 / 0.458 |
| slope20 (+ = with bounce) | 0.475 | 0.539 | 0.465 / 0.546 |
| es_div (+ = NQ led into line) | 0.545 | 0.462 | 0.546 / 0.467 |
| vol_regime | 0.527 | 0.495 | 0.522 / 0.492 |

## Round 1 — fade rule (6 variants, $19 RT)

| NQ EMA200 | n | net $/trade | t | win% | PF | placebo avg $/trade | ES $/trade (t) | verdict |
|---|---|---|---|---|---|---|---|---|
| 5m 1R | 5119 | −22.14 | −6.10 | 44.5 | 0.77 | −18.13 | −17.96 (−7.80) | FAIL |
| 5m 2R | 5119 | −17.04 | −3.35 | 31.8 | 0.86 | −16.18 | −19.30 (−6.06) | FAIL |
| 15m 1R | 1766 | −26.99 | −2.63 | 44.6 | 0.83 | −21.35 | −16.49 (−2.41) | FAIL |
| 15m 2R | 1766 | −21.05 | −1.47 | 31.8 | 0.90 | −24.90 | −8.02 (−0.85) | FAIL |
| 60m 1R | 465 | −35.96 | −0.92 | 41.7 | 0.88 | −28.54 | −42.77 (−1.72) | FAIL |
| 60m 2R | 465 | −63.49 | −1.20 | 29.2 | 0.85 | −50.69 | −21.54 (−0.61) | FAIL |

Positive DEV years (of 9): 1, 1, 1, 2, 3, 3. Both halves negative in every variant. Gross before costs ≈ +$2 to −$45/trade: the fade has no gross edge, and costs make it clearly negative.
**Round 1: no variant passes.**

## Round 2 — ML, one shot (HGB, walk-forward 2018-01 .. 2023-11, 24-bar embargo)

| NQ | OOS AUC EMA200 | AUC placebos | trades (fade/break) | net $/trade | t | placebo avg $/trade | ES $/trade (t) | verdict |
|---|---|---|---|---|---|---|---|---|
| 5m | 0.738 | 0.745–0.750 | 1208 / 1173 | −26.54 | −2.45 | −24.58 | −17.60 (−2.53) | FAIL |
| 15m | 0.766 | 0.763–0.789 | 489 / 406 | −17.48 | −0.58 | −16.66 | +32.70 (+1.59) | FAIL |
| 60m | 0.540 | 0.469–0.538 | 10 / 21 | −335.81 | −1.18 | −33.94* | −100.52 (−0.65) | FAIL |

*60m placebo 225/250 models never crossed 0.60/0.40 (0 trades, counted as $0). Calibration on 5m/15m is good (decile predicted vs observed within ~0.05); 60m predictions collapse to ~0.49 (too few events for min_samples_leaf=200).
The model separates BOUNCE from BREAK well (AUC 0.74–0.77) but does exactly as well on every placebo line, and the trades still lose: the predictable part is already in the next bar's open price.
**Round 2: no variant passes.**

## Checklist

| stage | variants | passed |
|---|---|---|
| Round 0: EMA200 bounce rate ≠ placebos (Bonferroni, 3 tf) | 3 (×2 instruments) | 0 — all p_bonf = 1.00 |
| Round 0: feature bins where EMA200 ≠ placebos | 31 / 31 / 31 bins NQ; 28 ×3 ES | 0 |
| Round 1: fade rules | 6 | 0 (all negative net, t from −0.9 to −6.1) |
| Round 2: ML | 3 | 0 (AUC passes on 5m/15m, everything else fails) |
| Hold-out | — | **not opened** (nothing qualified); no HOLDOUT_LOG.md entry |

## Ten plain sentences

1. When NQ touches its EMA 200 it bounces about 51% of the time on 5m and 15m and 48% on 60m, which is a coin flip.
2. The placebo lines (EMA 150, 175, 225, 250) bounce at 50–51% too, and the difference from EMA 200 is under one percentage point (permutation p_bonf = 1.00 on every timeframe, NQ and ES).
3. A slow approach raises the bounce rate a lot (65% in the slowest third vs 40% in the fastest on NQ 5m), but placebo lines show exactly the same 65% vs 39%.
4. A small-bodied touch bar with a long wick toward the line bounces about 72% of the time and a big-bodied bar 32%, and placebo lines show the same 72% / 32%.
5. Heavy volume on the touch bar lowers the bounce rate (46% vs 55% for light volume), equally on placebo lines.
6. A line sloping in the bounce direction helps a little (54% vs 48%), equally on placebo lines.
7. Low volatility helps slightly (53% vs 50%), equally on placebo lines; time of day and the number of same-direction bars into the level show no consistent effect.
8. When NQ ran into the line harder than ES did, bounces were rarer (46% vs 55%), and again placebo lines matched.
9. None of the 177 bin comparisons (93 NQ, 84 ES) on NQ and ES showed EMA 200 behaving differently from the placebo lines, so none of these conditions is specific to EMA 200.
10. Fading every touch loses $17–64 per trade after $19 costs on all six variants. The ML filter also loses, even though it sorts bounces from breaks well, because the same predictability shows up on every line and is already priced into the next bar's open.

## Honest paragraph

No edge. EMA(200) is not a special level in NQ or ES on 5m, 15m or 60m bars from 2015 to 2023: price reacts to it exactly as it reacts to EMAs 25–50 periods either side, and fading the touch loses money before and after costs. The conditions that do move the bounce rate (approach speed, touch-bar body/wick, volume) are general facts about any line the price is crossing. Most of them are partly mechanical: they record where the touch bar closed relative to the line, and the label is measured from the line. That is why a shallow model reaches AUC 0.74–0.77 on every line, and why that does not turn into profit when you enter at the next open. Placebo events overlap in time with EMA200 events, so the permutation and z-tests are approximate, but the effect sizes are so close to zero that this does not change the conclusion. The hold-out stays sealed. Per the pre-registration there is no Round 3.

## Addendum — broad search on user request (PREREG_EMA_SEARCH.md, ema_search.py)

- Rules: 122,148 configs = EMA {20,50,100,150,200,250} × {5m,15m,60m} × fade/break × target {1,2,3} ATR × stop {0.5,1,1.5} ATR × 377 filters (none, every single feature bin, every 2-bin conjunction).
  TRAIN 2015–2020 (n≥100, t>3): **1** config (5m EMA250 break 2R, stop 1.5 ATR, high volume & 4+ bars in: +$72.7/trade, t 3.12, n 109). VALIDATION 2021–2023-11: −$41.6/trade → dead. ES: t 0.69.
- ML: 144 walk-forward HGB configs (target = trade profitable after costs, measured from entry). TRAIN: 0 configs with n≥100 and t>3. Best with real size: 5m EMA50 break 1R, +$28.9 (t 1.72), validation +$20.4 (t 0.77), ES −$1.0.
- Under pure noise, tens to ~165 configs would be expected to clear t>3 in-sample. Getting 1 means costs push almost every config below zero: the touch/bounce family is worse than random after $19.
- Hold-out: not opened (no survivor).
