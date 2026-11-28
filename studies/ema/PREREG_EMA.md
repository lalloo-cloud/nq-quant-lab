# PREREG_EMA — EMA(200) touch reaction study

Written 2026-11-28 before any code touched the real data (only CSV header/last row
inspected for format and end date). Never edited afterwards. Files: ema_*.

## Hypothesis
When price touches EMA(200) it bounces, and the reaction depends on volume, volatility
regime and momentum into the level. Placebo lines decide whether "200" is special.

## Data
- NQ: data\NQ_1m.csv (primary). ES: data\ES_1m.csv (replication). harness.load_1m (America/New_York).
- All sessions (RTH + overnight), bars as they occur (no session filtering, no gap filling).
- Additive back-adjustment on the 1m series: a roll = change of `instrument_id` between consecutive
  rows. gap = open(first bar of new contract) - close(last bar of old). adj_price = price - cumulative
  gap up to and including that bar (applied to O,H,L,C). Number of rolls reported.
- Resample to 5m, 15m, 60m OHLCV, left-labeled, left-closed (pandas default origin), empty bins dropped.
- Costs $19 round trip. NQ $20/pt, ES $50/pt.
- ATR = 14-bar Wilder ATR (TR with previous bar close; RMA alpha=1/14, seeded with the first TR) on the same timeframe.

## Split
- DEV = 2015-01-01 .. 2023-11-30. HOLD-OUT = 2023-12-01 .. 2026-11-30 (data ends 2026-11-24), sealed.
  Opened at most once, only for a variant that passed every earlier stage; logged in HOLDOUT_LOG.md.
- Indicators are computed on the full continuous series (causal, so no information flows back);
  events are tagged DEV/HOLD-OUT by touch-bar timestamp. Only DEV events are analysed before a hold-out run.

## Definitions (fixed)
- Lines: EMA(N) of close, alpha=2/(N+1), seeded with the first close. N=200 (test); placebos N=150,175,225,250.
- Warm-up: no event at bar index < 400 (per timeframe series).
- TOUCH at bar t: low[t] <= L[t] <= high[t]; previous bar entirely on one side: low[t-1] > L[t-1]
  (APPROACH SIDE s=+1, above) or high[t-1] < L[t-1] (s=-1, below); and no bar in t-20..t-1 contains its own
  line value (cooldown). Only the first bar of a touch is recorded.
- line_t = L[t], atr_t = ATR[t] (values at touch-bar close).
- OUTCOME using bars t+1 .. t+24 only (H=24): up = line_t + s*atr_t (bounce level), dn = line_t - s*atr_t
  (break level). For each bar in order: bounce_hit = (s=+1: high>=up; s=-1: low<=up), break_hit analogous.
  First bar with a hit decides: BOUNCE / BREAK; both in same bar = AMBIGUOUS (excluded, counted);
  neither in 24 bars (or series ends) = NONE.
- FEATURES (all from bars <= t):
  1. vol_ratio = volume[t] / mean(volume[t-50..t-1])
  2. approach_speed = s*(close[t-10] - close[t]) / atr_t   (+ = moved toward the line)
  3. dist20 = s*(close[t-20] - L[t-20]) / atr_t
  4. slope20 = s*(L[t] - L[t-20]) / atr_t   (+ = line slopes in the bounce direction)
  5. vol_regime = atr_t / median(ATR[t-249..t]) -> terciles
  6. body_frac = |close-open|/(high-low) of bar t (0 if range 0)
  7. wick_toward = (s=+1: (min(o,c)-low); s=-1: (high-max(o,c))) / (high-low) of bar t
  8. tod by bar CLOSE time (label+tf), ET: OPEN_HR (09:30,10:30], MIDDAY (10:30,15:00], CLOSE (15:00,16:00], else OVERNIGHT
  9. consec = number of consecutive bars ending at t-1 whose close-open is toward the line (s=+1: close<open)
  10. es_div (NQ only) = -s*[ (NQc[t]-NQc[t-10])/ATR_NQ[t] - (ESc[t]-ESc[t-10])/ATR_ES[t] ] using the ES bar with the
      same label (NaN if missing). + = NQ moved toward the line more than ES.
- Bins: continuous features (1,2,3,4,5,6,7,10) -> terciles, cut points from DEV events of all 5 lines pooled,
  per instrument and timeframe. consec -> {0-1, 2-3, 4+}. tod -> 4 categories.

## Round 0 — event study (DEV)
- Per timeframe x line: N events, N ambiguous, P(BOUNCE), P(BREAK), P(NONE) over non-ambiguous events, Wilson 95% CI.
- Permutation test per timeframe: stat = P_B(200) - mean_{placebo}(P_B(line)); pool non-ambiguous events of the 5 lines,
  shuffle line labels 5000 times (seed 0), two-sided p; Bonferroni x3 across timeframes (alpha 0.05).
  Caveat: events of nearby lines overlap in time; the permutation test treats them as exchangeable.
- Event-time path: mean of s*(close[t+k] - close[t])/atr_t for k=-24..24, EMA200 vs mean of placebo-line paths, ±2 SE; PNG per tf in ema_plots\.
- Feature table: P(BOUNCE), P(BREAK), n per bin for EMA200 and for pooled placebos; two-proportion z-test on P(BOUNCE);
  "significant" = p < 0.05 / (number of bins tested in that timeframe).
- Event catalogue (all instruments/lines/tfs, DEV + hold-out rows flagged, hold-out outcomes left blank until opened) -> ema_events.csv.
- Ten plain sentences in RESULTS_EMA.md.

## Round 1 — rule simulation (6 variants: {5m,15m,60m} x {1R,2R})
- Every non-filtered touch event (all events incl. NONE/AMBIGUOUS labels; the trade does not know the label).
- FADE: direction d = s. Entry = open[t+1]. R = atr_t. Stop = line_t - s*atr_t. Target = entry + d*k*atr_t, k in {1,2}.
- Bars t+1..t+24: stop fill = stop price, or the bar open if the open is already beyond it; target fill = target price.
  Stop and target in the same bar -> stop. Otherwise exit at close[t+24] (or last available bar).
- If entry is already beyond the stop (open[t+1] past the stop) the trade is taken and stopped at open (≈ zero gross).
- One contract per event; overlapping trades allowed. PnL = d*(exit-entry)*$pt - $19.
- Stats on per-trade net $: n, total, mean, t = mean/(sd/sqrt n), win%, PF.
- Placebo lines run identically as controls (not counted as variants).
- PASS (all required): DEV mean net > 0 with t > 3; net > 0 in both halves (H1 2015-01-01..2019-06-15, H2 2019-06-16..2023-11-30);
  net > 0 in >= 5 of 9 DEV years; EMA200 net $/trade > mean of the 4 placebo lines' net $/trade;
  ES same variant: same sign and t > 2.

## Round 2 — ML (ONE shot, 3 variants: one per tf), run after Round 1 is written up
- sklearn HistGradientBoostingClassifier(max_depth=3, max_leaf_nodes=8, learning_rate=0.05, max_iter=150,
  min_samples_leaf=200, l2_regularization=10.0, max_features=1.0, early_stopping=False, random_state=42),
  tod passed as categorical. Features: 1-10 above as raw values (vol_regime as the raw ratio), es_div omitted for ES.
- Target: BOUNCE(1) vs BREAK(0); NONE and AMBIGUOUS dropped from training. All events (incl. NONE) are scored and traded.
- Walk-forward: test years 2018..2023 (2023 to 11-30). Model for year Y trained on labelled events with touch time < Jan 1 of Y
  and bar index <= (index of first bar of Y) - 1 - 24 (24-bar embargo), from 2015-01.
- Trade: p = P(BOUNCE). p > 0.60 -> FADE 2R as Round 1. p < 0.40 (P(BREAK) > 0.60) -> BREAK: d = -s, entry open[t+1],
  stop = line_t + s*atr_t, target = entry + d*2*atr_t, same fill rules. Else skip.
- Report OOS AUC (BOUNCE vs BREAK events), Brier, decile calibration table.
- Placebos: same frozen pipeline trained/tested on each placebo line's own events.
- PASS: OOS 2018-01..2023-11 mean net > 0, t > 3; both halves (2018-01..2020-12, 2021-01..2023-11) > 0; >= 4 of 6 years > 0;
  beats mean placebo net $/trade; ES same sign and t > 2; OOS AUC > 0.55.

## Stopping rule
No Round 3. Nothing added after seeing results. If nothing passes: "no edge", stop, hold-out stays sealed.
Lookahead guarded by assertions in code (truncation/perturbation tests on sampled events).
