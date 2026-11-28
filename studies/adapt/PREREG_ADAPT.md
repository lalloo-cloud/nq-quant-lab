# PREREG_ADAPT — adaptive Hedge over fixed experts + walk-forward ML (NQ daily)

Written 2026-11-28, BEFORE any code touches real data. Never edited afterwards.
Files: adapt_lib.py, adapt_test.py, results_adapt.txt, RESULTS_ADAPT.md, data_adapt\.

## Data
- Databento GLBX.MDP3, ohlcv-1d, NQ.v.0 and ES.v.0 (stype_in=continuous), start 2010-06-01, end 2026-11-27 (exclusive, ≥24 h ago).
  get_cost printed first; abort if total > $1. Cached in data_adapt\, never refetched.
- Dates: inner join of NQ and ES dates (needed for the ES−NQ feature; same dates for both pipelines).
- Roll day: instrument_id differs from the previous row (per instrument). On roll days, log return = 0 and point change = 0.
- Adjusted price: P_t = exp(cumsum(log returns)) × first close (ratio-adjusted continuous price, no roll gaps).
  SMAs, trailing returns, vol and distance features use this adjusted series. Point P&L uses raw close-to-close changes (0 on roll days).
- Gap = open_t / close_{t-1} − 1 (0 on roll days). Range position = (close − low)/(high − low), 0.5 if high == low.

## Timeline
WARM-UP 2010-06-01 → 2013-12-31 · DEV 2014-01-01 → 2022-12-31 · HOLD-OUT 2023-01-01 → 2026-11-26.
DEV runs load data truncated at 2022-12-31 (hold-out is physically absent). HOLD-OUT is run once, only if stages a–f pass,
as a continuation of the same walk-forward (the learner starts at the first DEV day and keeps running); metrics on hold-out days only.

## Trade / cost model
- Decide at close t, hold position p_t ∈ {−1,0,+1} from close t to close t+1. P&L_{t+1} = p_t × ΔP_{t+1} (points).
- Cost: $9.50 per contract traded, |p_t − p_{t−1}| contracts, charged on day t+1's P&L. Holding a non-zero position across a roll day
  costs an extra 2 × $9.50 (the roll trade). NQ $20/pt, ES $50/pt. Each expert's net daily P&L is computed with this model.
- BUY_HOLD: long from the first DEV close, one $9.50 entry, no other costs (no roll costs).

## Experts (K = 11; positions decided with data through close t only)
1 ALWAYS_LONG +1 · 2 CASH 0 · 3 TREND_SMA200 +1 if P_t > SMA200_t else 0 · 4 TSMOM_252 sign(P_t/P_{t−252} − 1) ·
5 TSMOM_21 sign(P_t/P_{t−21} − 1) · 6 MEANREV_5 −sign(P_t/P_{t−5} − 1) ·
7 VOL_TARGETED_LONG +1 if vol20_t < median(vol20 over t−251..t) else 0 (vol20 = std of the last 20 log returns, ddof=1) ·
8–10 COIN_A/B/C: ±1 per day from numpy default_rng(seed 101/202/303), drawn once over the full date index (a truncated index sees the same prefix) ·
11 ML_GBM (below). sign(0) = 0. Missing history → position 0.

## ML_GBM
- HistGradientBoostingClassifier(max_depth=2, max_iter=100, learning_rate=0.05, min_samples_leaf=100, l2_regularization=1.0,
  early_stopping=False, random_state=0). Fixed, never tuned.
- Features at t: log returns over 1, 5, 21, 63 days; vol20; vol20/vol252 (vol252 = std of last 252 log returns); P/SMA50 − 1 and P/SMA200 − 1 (percent);
  range position; gap; (ES 5-day log return − NQ 5-day log return). Rows with any NaN feature are not used.
- Label for row j: 1 if log return_{j+1} > 0 else 0; rows whose next day is a roll day (return forced to 0) are excluded from training.
- Retrain on the first trading day of every month from 2014-01 on. Training rows: all j with j ≤ m − 6, where m is the index of that first trading day
  (label day j+1 ≤ m − 5: 5-day embargo). The model is used for decisions on days m … (next retrain − 1).
- Position = +1 if P(up) > 0.55, −1 if < 0.45, else 0. Before the first model (warm-up): 0.

## Aggregator ADAPTIVE (fixed-share Hedge)
- Starts at the first DEV day with uniform weights, update counter t = 1.
- After day d's outcome: loss_i = clip(0.5 − r_{i,d}/(6 s_d), 0, 1), r = expert i's net P&L in points on day d,
  s_d = std(ddof=1) of the traded instrument's point changes over the 60 days ending at d (roll days count as 0).
  w_i ← w_i · exp(−η_t loss_i), η_t = sqrt(8 ln K / t); normalise; w ← (1 − α) w + α/K, α = 0.01; t ← t + 1.
- Decision at close d (after the update): score = Σ w_i p_{i,d}; position +1 if score > 0.33, −1 if < −0.33, else 0.
- The first DEV decision uses uniform weights.

## Comparison systems (identical P&L/cost code)
FROZEN_EQUAL (w = 1/K forever, same ±0.33 threshold) · ADAPTIVE_NO_ML (K = 10, same η formula with K = 10) · ML_ONLY (expert 11's positions) · BUY_HOLD.

## Metrics (DEV, daily $ P&L incl. flat days)
net $; annualised $ (mean × 252); annualised vol $ (std × √252); Sharpe = mean/std × √252; t = mean/(std/√n); max DD $ (on the cumulative $ curve);
average |position|; contracts traded per year; net $ by calendar year. Weights: final, time-average, and year-end weight per expert.

## Pass bar (ADAPTIVE only; stop at the first failed stage)
a. DEV Sharpe > 0.6, t > 2.5, net > 0 in more than half of DEV calendar years (≥ 5 of 9).
b. DEV Sharpe(ADAPTIVE) > Sharpe(FROZEN_EQUAL).
c. Mean final DEV weight of COIN_A/B/C ≤ 1.2/K = 0.109. Otherwise the learner is broken: stop and say so.
d. Sharpe(ADAPTIVE) > Sharpe(BUY_HOLD), OR |maxDD(ADAPTIVE)| < |maxDD(BUY_HOLD)| × avgabs(ADAPTIVE), i.e. better than buy & hold scaled to the same exposure.
e. Permutation: per day, the vector (close-to-close log return, log(open/prev close), log(high/prev close), log(low/prev close), roll flag) for NQ and ES jointly;
   bars from 2010-06 to 2022-12 permuted in contiguous 20-day blocks (same permutation for NQ and ES), prices rebuilt from the first close;
   rerun the full ADAPTIVE walk-forward (incl. ML retraining) 500 times (seeds 0..499; 300 if too slow, reported);
   p = share of nulls with DEV Sharpe ≥ the real one; need p ≤ 0.05.
f. Same frozen pipeline on ES (ES traded, $50/pt, same features incl. ES−NQ 5-day): DEV Sharpe > 0.3 and the same sign as NQ.
g. HOLD-OUT, one run: net > 0 after costs and Sharpe > 0.4.

## No-lookahead check
The code asserts, for a sample of decision days t, that features and expert positions computed on data truncated at t equal the full-data values at t.

## Addendum 2026-11-28 (before any data received)
GLBX.MDP3 availability starts 2010-06-06 (API error 422 on 2010-06-01). Start date = 2010-06-06. Nothing else changed.
