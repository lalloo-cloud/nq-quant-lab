# PREREG_GAP — CME opening gaps (NWOG / DWOG): fill vs mirror, fade rules, one-shot ML

Written 2026-11-28 BEFORE any code touches real data. Never edited afterwards.
Prior trials in this project: ~18 rules + 644-rule zoo + 4-variant path family, all no edge. This family: 4 rules + 2 ML variants (+ controls).

## Data
- `data\NQ_1m.csv` primary, `data\ES_1m.csv` replication; all hours; `harness.load_1m` (America/New_York). Bar timestamp = bar start.
- Costs $19 round trip. NQ $20/pt, ES $50/pt.

## Events
- DWOG: pre-gap day D = Mon..Thu. Pre bar = 16:59 bar of D, post bar = 18:00 bar of D.
- NWOG: D = Friday. Pre bar = 16:59 bar of Friday, post bar = 18:00 bar of Sunday D+2.
- The break is exactly 1 h (DWOG) / 49 h (NWOG) iff the last bar before 17:00 on D starts at 16:59 and the first bar at/after 17:00 starts at 18:00 on D (DWOG) / D+2 (NWOG). Otherwise skip ("timing"). This also skips weeks with a Friday/Monday holiday schedule change.
- L = close of pre bar. open = open of post bar. G = open − L (signed points).
- Event window = post bar through the last bar starting before 09:30 ET of the next morning (D+1 for DWOG, D+3 = Monday for NWOG).
- Skip ("roll") if instrument_id is not constant across the pre bar and every window bar.
- Skip ("empty") if the window has < 60 bars.
- Size filter NQ: NWOG |G| >= 15, DWOG |G| >= 8. ES (same multiple of the $19 cost in points): NWOG |G| >= 6, DWOG |G| >= 3.25. Smaller = skip ("small").
- Skip counts by reason are reported. Event date = D. DEV = D in 2015-01-01..2023-11-30. HOLD-OUT = D >= 2023-12-01 (sealed).

## Fill / mirror
- Search starts WITH the post bar (its high/low occur after its open). Gap-up (G>0): L is touched when low <= L; gap-down: high >= L.
- Mirror M = open + G. Gap-up: M touched when high >= M; gap-down: low <= M.
- Touch time = start time of the first touching bar. Buckets, cumulative, from the post bar: first 60 min (bar start < open+60 min), to 03:00 ET, to 08:00 ET, to 09:30 ET.

## Daily session data / features (all from bars strictly before the post bar's open unless stated)
- CME session for date X = bars from 18:00 ET of the previous weekday-evening to 16:59 ET of X. Session H, L, C (C = 16:59-or-last bar close), instrument_id of last bar.
- TR = max(H−L, |H−Cprev|, |L−Cprev|); if contract differs from the previous session, TR = H−L. ATR14 = mean TR of the 14 sessions ending with session D (session D is complete at the pre bar).
- gap_atr = |G|/ATR14; gap_sign = sign(G).
- dow = weekday of D (DWOG only; NWOG is always Friday).
- ret_1d = C_D/C_{D−1} − 1, ret_5d = C_D/C_{D−5} − 1 (NaN if contract differs). prior-week sign = sign(ret_5d).
- range_regime = (H_D − L_D)/ATR14 of sessions D−14..D−1.
- gap_vs_wk = |G| / (max H − min L over sessions D−4..D).
- holiday_week = the Mon–Fri week containing the trading morning that ends the window has a weekday with no NQ bars between 09:30 and 15:59 ET (exchange calendar, known in advance).
- es_same_sign, es_rel_size: ES event at the same timestamps (if valid by ES rules except size filter): sign(G_ES)==sign(G_NQ), (|G_ES|/ATR_ES)/(|G_NQ|/ATR_NQ); NaN if no ES event. (For the ES replication: the NQ counterpart.)
- Descriptive only (not known at the open, used in the failure study only): vol30 = volume of the first 30 window minutes / mean of the same quantity over the previous 20 events of the same type; asia_range = (max high − min low) of window bars 18:00..02:59, / |G|.
- Code asserts every feature uses only bars with start time < the post bar open (or < the decision bar for EXTENSION), and every outcome only bars at/after the entry bar.

## ROUND 0 — event study (DEV, NQ, descriptive)
- P(touch L) and P(touch M) per bucket, per gap type, also split by gap sign.
- Paired permutation test per (type, bucket): d_i = 1{L touched} − 1{M touched}; null = random sign flip of each d_i (swapping which level is "real"); 5000 flips, numpy default_rng(1); two-sided p on mean d; Bonferroni ×8.
- Path study (filled events): max extension away from the level before the touch bar, in |G| units (gap-up: (max high of bars before the touch bar − open)/|G|, floored at 0; mirrored for M); median minutes to touch; histogram of touch hour (ET). Same for M.
- Failure study (L not touched by 09:30): max run away over the window in |G| units, share > 2|G|; medians of gap_atr, share gap-up, dow distribution, prior-week sign, vol30, range_regime, holiday_week for filled vs unfilled; same split for M.
- Catalogue -> gap_events.csv (DEV + hold-out rows present but hold-out outcome columns blank until/unless the hold-out is opened).

## ROUND 1 — rules (4 variants) + mirror controls, 1 contract, $19/trade
Exit levels: when a bar's range contains the stop, exit at the stop (or the bar open if the open is already beyond it); target likewise (or the open if beyond). Stop and target in the same bar -> stop. Time exit at the close of the last window bar. Entry bar's own high/low count.
- *_IMMEDIATE: enter at the post bar open toward L. Target L. Stop = entry + |G| on the far side (= M).
- *_EXTENSION: trigger = first window bar whose extreme reaches 0.5|G| beyond the open AWAY from L (gap-up: high >= open + 0.5|G|). Enter at the NEXT bar's open toward L; stop = entry + 0.5|G| away from L; target L. Skip if no trigger, if the trigger is the last window bar, or if the entry open is already at/through L.
- Controls: identical with L replaced by M and "away from L" by "away from M" (IMMEDIATE control: toward M, target M, stop at L; EXTENSION control: trigger 0.5|G| beyond the open away from M, enter toward M, stop entry+0.5|G| away from M, target M).
- Metrics: n, net $, avg, win %, PF, t (per trade), Sharpe (per-event-date P&L series of trades ×√252·… reported as avg/sd·√(trades per year)), max DD, net by year.
- PASS (all): DEV net > 0; t > 2.7; net > 0 in H1 (2015-01-01..2019-06-30) and H2 (2019-07-01..2023-11-30); net > 0 in >= 5 of 9 years 2015..2023; control net <= 0.5 × real net; ES (ES thresholds, same rule) net > 0 and t > 2.

## ROUND 2 — ML, one shot, 2 variants (NWOG_ML, DWOG_ML)
- sklearn HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05, min_samples_leaf=40, l2_regularization=1.0, early_stopping=False, random_state=0).
- Label: L touched by 09:30. Features (known at the post bar open): gap_atr, gap_sign, dow (DWOG only), ret_1d, ret_5d, range_regime, gap_vs_wk, es_same_sign, es_rel_size, holiday_week. NaN passed through natively.
  "Asia range so far" and "first-30-minute volume" are NOT known at the IMMEDIATE decision (the open) and are excluded as lookahead.
- Walk-forward: test year Y = 2018..2023 (2023 to Nov); train on DEV events of the same type whose window ended at least 24 h before Y-01-01 00:00 ET. Refit yearly.
- Trade IMMEDIATE mechanics when P(fill) > 0.65. Control = IMMEDIATE mirror control on the same selected events.
- Report pooled OOS AUC and a 5-bin calibration table (predicted vs realised).
- PASS (all): AUC > 0.55; net > 0; t > 2.7; net > 0 in 2018-01..2020-12 and 2021-01..2023-11; >= 4 of 6 years net > 0; control net <= 0.5 × real net; ES (same pipeline on ES events, NQ as the "other" instrument) net > 0 and t > 2.

## Hold-out / paper
Only a variant passing every stage gets ONE hold-out run (net > 0 after costs, t > 2), logged in HOLDOUT_LOG.md as a trial; only then PAPER_SPEC_GAP.md (forward-only). No Round 3, no re-runs, no added variants, no changed thresholds/lookbacks/sizes, no sign flips.
