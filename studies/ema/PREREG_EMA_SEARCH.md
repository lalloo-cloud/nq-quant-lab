# PREREG_EMA_SEARCH — broad rule + ML search over MA-touch events (written before running)

User requested "try everything". This is an explicit data-mining search; every config counts as a trial.
Data/definitions/costs as PREREG_EMA.md (touch, cooldown 20, warm-up 400, ATR14, $19, fills, stop-first ambiguity).

## Search space (rules)
- Lines EMA N in {20, 50, 100, 150, 200, 250}; tf {5m, 15m, 60m}.
- Mode: FADE (d = s) or BREAK (d = -s). Entry open[t+1]. Stop = line - d*m*ATR, m in {0.5, 1, 1.5}.
  Target = entry + d*k*ATR, k in {1, 2, 3}. Time exit 24 bars.
- Filters: none; one bin of one feature (vol_ratio, approach_speed, dist20, slope20, vol_regime, body_frac,
  wick_toward terciles; tod 4 cats; consec 0-1/2-3/4+); or a conjunction of two bins of different features.
  Tercile cuts from TRAIN events only. es_div excluded (needs to run on ES too).

## Search space (ML)
- HGB (PREREG_EMA settings except min_samples_leaf=50), target = trade net > 0 for the given (mode, k, m=1).
  Features 1-9. Walk-forward yearly refit from 2015 (first test year 2018), 24-bar embargo.
  Grid: lines x tf x mode x k{1,2} x threshold{0.55,0.60}.

## Funnel (fixed)
1. TRAIN = 2015-01..2020-12 (ML: 2018-01..2020-12 out-of-sample). Need n >= 100, mean net > 0, t > 3.
2. VALIDATION = 2021-01..2023-11: mean net > 0, t > 2 (NQ).
3. ES, full DEV (same config, ES-own cuts/models): mean > 0, t > 2.
4. Survivors ranked by TRAIN t; at most the top 3 go to HOLD-OUT (2023-12..2026-11) once, logged in HOLDOUT_LOG.md.
   Hold-out pass: mean net > 0 and t > 2.
Everything is reported, including number of configs tried and how many would pass step 1 by chance.
