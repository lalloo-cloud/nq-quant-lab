# PREREG_PATH — opening-path day-type clustering

Written 2026-11-28 BEFORE any code touches real data. Never edited afterwards.
Prior history: ~18 earlier rules + 644-rule feature zoo (no edge). This family = 4 variants.

## Data / session validity
- `data\NQ_1m.csv` primary, `data\ES_1m.csv` replication; `harness.load_1m` (America/New_York). RTH 09:30–15:59 only.
- Complete session = all 390 one-minute bars 09:30..15:59 present.
- Day d is VALID iff: complete; one instrument_id for all 390 bars; the immediately preceding trading date with any RTH bar has a 15:59 bar whose instrument_id equals d's (no roll within or across sessions).
- Trailing stats use the previous 20 complete sessions (before d, roll status irrelevant for within-day quantities). If fewer than 20 exist, d is not used.

## Notation (day d, window W in {60, 90})
- Bars m = 1..390 (m=1 is the 09:30 bar). O_m, H_m, L_m, C_m, V_m. O = O_1.
- Window = bars 1..W (last window bar ends at 10:30 for W=60, 11:00 for W=90). Decision bar = bar W+1 (10:30 / 11:00 bar).
- AR_d = mean over the previous 20 complete sessions of ln(RTH high / RTH low).
- Everything in the feature vector uses only bars 1..W of d and trailing stats from sessions before d -> no lookahead.

## Features
Per window bar: increments relative to the previous bar close (C_0 := O):
r_m = ln(C_m/C_{m-1}), h_m = ln(H_m/C_{m-1}), l_m = ln(L_m/C_{m-1}).
Path P_j = sum_{m<=j} r_m (= ln(C_j/O)), window high WH = max_m (P_{m-1}+h_m), window low WL = min_m (P_{m-1}+l_m), with P_0 = 0.
Feature vector (W/5 + 3 values):
1. Path points P_5, P_10, ..., P_W, each divided by AR_d.
2. gap = ln(O / prior 15:59 close) / AR_d.
3. evol = ln( sum_{m<=W} V_m / mean of the same-window volume over the previous 20 complete sessions ).
4. shape = ln( (WH - WL) / max(|P_W|, 0.1*AR_d) ).
DECOY: the W bar-increment tuples (r_m, h_m, l_m) are randomly permuted before building P, WH, WL (gap, evol unchanged; P_W unchanged). Permutation for day d: numpy default_rng(1000003*W + d.toordinal()).permutation(W). Deterministic per day.

## Model (fit on training days only, per refit)
- Z-score each feature with training mean / sd (ddof=0).
- PCA to 3 components (SVD of the standardised training matrix).
- k-means, k = 4, k-means++ init, 20 restarts (seeds 0..19 via numpy default_rng(seed)), max 300 Lloyd iterations, keep lowest inertia. Implemented in numpy (no sklearn available).
- Outcome y_d = rest-of-day log return ln(C_390 / O_{W+1}).
- Cluster lean: mean of y over training days in the cluster; SE = sd(ddof=1)/sqrt(n). Trade the cluster iff |mean| > 1.5·SE: LONG if mean>0, SHORT if mean<0; else flat.
- Test day label = nearest training centroid (Euclidean, in the training PCA space with training z-scoring).

## Walk-forward
Expanding window. Refit each January 1 of year Y on all valid days with date < Y-01-01 (first fit: 2015-01..2017-12, applied to 2018). Model for year Y applies to all days of Y.
- DEV = 2018-01-02 .. 2023-11-30 (models fit for 2018..2023).
- HOLD-OUT = 2023-12-01 .. end of data. Dec 2023 uses the 2023 model; 2024/2025/2026 models train on all prior days (incl. earlier hold-out days, outcomes are in the past). Sealed until Step 4, computed once.

## Trades
1 contract, entry at O_{W+1}, exit C_390. P&L = side·(C_390 − O_{W+1})·pv − $19. NQ pv 20, ES pv 50.

## Variants (4) + nulls
REAL_60, REAL_90, DECOY_60, DECOY_90. Nulls: ALWAYS_LONG_60 (enter 10:30 bar open), ALWAYS_LONG_90 (11:00 bar open), on the same valid days.

## Metrics
n trades, net $, avg/trade, win %, PF, t = mean/(sd/√n) per trade, Sharpe = daily P&L (zeros on flat valid days) mean/sd·√252, max DD on cumulative daily P&L, net by calendar year, cluster sizes and training leans (mean y, t) for every refit.

## Permutation calibration (Step 2)
For each variant: 1000 shuffles (numpy default_rng(11)). Data = valid days 2015-01 .. 2023-11 (hold-out excluded). Split day sequence into consecutive 20-day blocks, permute block order, reassign the outcome tuple (y, C_390 − O_{W+1}) of the permuted days to the original dates. Rerun the full walk-forward and record DEV t. p = (1 + #{|t_null| >= |t_real|}) / 1001.
Implementation note: features and therefore PCA/k-means fits do not depend on outcomes, so cluster assignments are computed once and reused; this is exactly equivalent to rerunning the whole pipeline. Reported, not part of the pass bar (Step 2 is calibration).

## Pass bar (REAL_W only; stop at first failed stage)
1. DEV: net > 0 after costs, t > 2.5, net > 0 in both halves (H1 = 2018-01-02..2020-12-31, H2 = 2021-01-01..2023-11-30), net > 0 in >= 4 of 6 calendar years 2018..2023.
2. Beats ALWAYS_LONG_W in DEV: higher avg/trade AND higher Sharpe.
3. DECOY_W DEV |t| < 1.5.
4. ES: identical pipeline refit on ES data, DEV net > 0 and t > 1.5.
5. HOLD-OUT (once): net > 0 and t > 2.
Any failure = no edge for that variant. No tuning, no re-runs, no sign flips, no new variants.
