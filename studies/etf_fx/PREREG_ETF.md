# PREREG_ETF — four published tactical strategies vs always-invested benchmarks

Written 2026-11-28 before any code touched real data. Never edited afterwards. Files etf_*, data in data_etf\.

## Data
- yfinance daily, auto_adjust=True (adjusted close incl. dividends). Cached in data_etf\ as CSV; never refetched if present.
- ETFs: SPY EFA EEM IEF TLT DBC GLD VNQ BIL SHY; sectors XLB XLE XLF XLI XLK XLP XLU XLV XLY.
  (EEM, TLT, GLD fetched as specified but not used by any of the four rules.)
- FX: EURUSD=X GBPUSD=X USDJPY=X AUDUSD=X USDCAD=X USDCHF=X NZDUSD=X. Traded as quoted (long pair = long base ccy).
  Daily return = close/prev close - 1. Carry/swap NOT modelled.
- Calendar: ETF strategies on the SPY trading calendar; FX on the union of FX dates, forward-filled within a pair only
  for alignment (no return on filled days). Non-positive or missing FX closes dropped.
- Cash: daily return of BIL where BIL has data, SHY before that (spliced return series, "CASH").
- Eligibility: an asset is usable at a signal date only with >= 300 trading days of its own history up to that date.
  A strategy (and its matching benchmarks) starts at the first month-end where ALL its assets are eligible.

## Mechanics (all strategies)
- Signal day = last trading day of each month, using closes through that day only. New target weights apply from
  the next trading day's return onward. Between rebalances weights drift with returns.
- Turnover at a rebalance = sum |target - drifted weight| over all legs including the cash ETF (cash trades also cost
  5 bps). Cost = 5 bps x turnover (ETFs), 3 bps x turnover (FX). Charged on the
  first day the new weights apply. Annual turnover = total turnover / years.
- Trailing N-day return = close[t]/close[t-N] - 1. SMA(210) for "10-month", SMA(200) for FX, on closes up to t.

## Strategies
1. GTAA_10M: 5 slots of 20% (SPY EFA IEF DBC VNQ); slot invested if close > SMA210, else CASH.
2. SECTOR_MOM_3: rank 9 sectors by 126-day return, top 3 at 1/3 each; if SPY close < SMA210 -> 100% CASH.
3. DUAL_MOM: winner = higher 252-day return of SPY/EFA; if winner's 252-day return > CASH 252-day return -> 100% winner, else 100% IEF.
4. FX_TREND_200: s_i = +1 if close > SMA200 else -1. Raw w_i = s_i / sigma_i (sigma = 60-day realised vol, annualised),
   normalised so sum|w| = 1. Scale c = 0.08 / sigma_p where sigma_p = annualised vol of the trailing 60 days of returns of
   the raw weighted basket (weights held fixed over that window). Final w = c*w_raw with sum|w| capped at 3.
   Monthly rebalance. No cash return (overlay; Sharpe on raw returns).
## Benchmarks (same start/end as the strategy they match)
- SPY_BUYHOLD (reported for all). EW5: SPY EFA IEF DBC VNQ 20% each, monthly rebalance (matches 1 and 3).
  EW9 sectors, monthly rebalance (matches 2). EW7_FX long 1/7 each, monthly rebalance, no leverage (matches 4).
  Benchmarks pay the same costs.

## Metrics
- CAGR, ann. vol, Sharpe = mean(r - cash)/sd(r - cash)*sqrt(252) for ETF strategies (excess over CASH);
  for FX raw returns. t = daily Sharpe * sqrt(n). Max drawdown on the net equity curve. Annual turnover.
  % of days with cash weight > 0, average cash weight, % days 100% cash. Net return by year. Correlation of daily returns to SPY.
  FX: P&L split long vs short legs (sum of w_i*r_i by sign of w_i).
- Periods: IS = start..2016-12-31, OOS = 2017-01-01..end, ALL.

## Pass bar (per strategy, OOS, all required)
1. Net Sharpe > 0.5. 2. Sharpe > matching benchmark's Sharpe. 3. Net total return > 0 in both halves of OOS (split at
   the OOS calendar midpoint). 4. Positive net return in > 50% of OOS calendar years (partial final year counts).
5. Max DD no worse (less negative or equal) than matching benchmark's. 6. Cash-year check: drop the OOS calendar year with
   the largest (strategy - benchmark) return; strategy Sharpe must still exceed the benchmark's on the remaining years.
Turnover and costs reported. Report share of time in cash and worst single year.
No variants, no lookback/universe/threshold/sign changes afterwards. No Round 2.
Lookahead: asserted in code (weights at month-end t computed from data truncated at t equal the full-data weights).
