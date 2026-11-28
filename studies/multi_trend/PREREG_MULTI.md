# PREREG_MULTI — diversified time-series momentum (futures, daily)

Written 2026-11-28 BEFORE any code has touched real data. Not to be edited afterwards.

## Data
- Databento GLBX.MDP3, schema ohlcv-1d, continuous volume-roll symbols `X.v.0` (stype_in=continuous).
- Universe (fixed): ES, NQ, RTY, YM, ZN, ZB, ZF, GC, SI, HG, CL, NG, 6E, 6J, 6B, 6A, ZC, ZS, ZW.
- Range 2010-06-01 to 2026-11-26 (exclusive end, i.e. data through 2026-11-25).
- A symbol that fails or starts late stays in the universe and enters when it has enough history.
- Return r_i,t = log(close_t / close_t-1); set to 0 on any day where instrument_id changes (roll). Count of zeroed roll days is reported.
- Calendar = union of all instruments' trading dates; an instrument with no bar on a date has r = 0 that day.
- Asset classes: equities ES NQ RTY YM; rates ZN ZB ZF; metals GC SI HG; energy CL NG; FX 6E 6J 6B 6A; ags ZC ZS ZW.

## Variants (exactly three)
1. TSMOM_12M: s = sign(sum of last 252 daily log returns).
2. TSMOM_BLEND: s = mean(sign(21d), sign(63d), sign(252d)) of summed log returns.
3. TREND_SMA: s = sign(close - SMA200(close)), on the continuous close.
An instrument is eligible on a date only once it has >= 252 return observations (same rule for all variants and the benchmark).

## Portfolio construction (identical for all, incl. EQUAL_WEIGHT_LONG with s = +1)
- On each rebalance date t (last trading day of each calendar week in the calendar), using data up to and including t's close:
  - sigma_i = 60-day std of daily simple returns (exp(r)-1), annualised x sqrt(252).
  - raw_i = s_i / sigma_i for eligible instruments, else 0.
  - Sigma = 60-day sample covariance of daily simple returns (annualised).
  - k = 0.10 / sqrt(raw' Sigma raw); w = k * raw. If sum|w| > 4, scale w down so sum|w| = 4.
- Weights w (fractions of NAV) are held constant from day t+1 through the next rebalance date inclusive.
- Daily gross portfolio return = sum_i w_i * (exp(r_i,t) - 1).
- Costs: 2 bps x sum|w_new - w_old| on each rebalance (charged on the first day the new weights apply), plus 2 bps x 2 x |w_i| on each roll day of instrument i (closing old + opening new contract). No carry.
- Benchmarks: EQUAL_WEIGHT_LONG (above with s = +1, same costs); ES_BUY_HOLD (1x long ES continuous, simple returns, no costs).

## Samples
- In-sample (IS): start of first valid weights through 2018-12-31. Out-of-sample (OOS): 2019-01-01 onward. Also ALL.

## Metrics (net of costs)
Annualised return (mean daily x 252), vol, Sharpe (mean/std x sqrt 252), t-stat (mean / (std/sqrt n)), max drawdown (on cumulative simple-return NAV), avg gross leverage, annual turnover (sum|dw| per year), net return by calendar year, per-asset-class contribution, correlation to ES daily returns.

## Pass bar (a variant passes only if ALL hold)
1. OOS net Sharpe > 0.5 AND OOS t-stat > 2.
2. Positive net Sharpe in both halves: IS > 0 and OOS > 0; additionally each half of the OOS period (split at its midpoint date) > 0.
3. Max drawdown reported.
4. OOS net Sharpe > EQUAL_WEIGHT_LONG OOS net Sharpe.
5. Breadth: at least 2 of the 3 variants have positive OOS net Sharpe. If this fails, nothing passes.
If no variant passes: verdict "no edge", stop. No added variants, changed lookbacks, or sign flips afterwards.
