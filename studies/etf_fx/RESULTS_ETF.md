# RESULTS_ETF — four published tactical strategies (PREREG_ETF.md)

Code: etf_lib.py, etf_test.py. Full output: results_etf.txt. Data: yfinance adjusted closes, cached in data_etf\, through 2026-11-27.
Costs: ETFs 5 bps × turnover, FX 3 bps × turnover. **FX carry/swap is NOT modelled.** Lookahead asserts passed (8 signal dates per strategy, future prices randomised → identical weights).

First dates: SPY 1993-01-29, EFA 2001-08-27, IEF/TLT/SHY 2002-07-30, EEM 2003-04-14, VNQ 2004-09-29, GLD 2004-11-18, DBC 2006-02-06, BIL 2007-05-30, sectors 1998-12-22; FX EURUSD/GBPUSD/NZDUSD 2003-12-01, USDCAD/USDCHF 2003-09-17, USDJPY 1996-10-30, AUDUSD 2006-05-16.
Starts (first month-end with all assets ≥ 300 days): GTAA 2007-04-30, SECTOR_MOM 2003-10-31, DUAL_MOM 2003-10-31, FX_TREND 2007-07-31.

## OUT-OF-SAMPLE 2017-01 .. 2026-11 (Sharpe = excess over cash for ETFs, raw for FX)

| strategy | CAGR | vol | Sharpe | t | max DD | turnover/yr | cost/yr | matching benchmark | bench CAGR | bench Sharpe | bench max DD | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| GTAA_10M | 5.73% | 6.92% | 0.50 | 1.57 | −8.85% | 4.07 | 0.20% | EW5 | 8.11% | 0.53 | −26.19% | **FAIL** |
| SECTOR_MOM_3 | 5.41% | 13.57% | 0.28 | 0.89 | −21.76% | 9.34 | 0.47% | EW9 | 12.95% | 0.66 | −36.69% | **FAIL** |
| DUAL_MOM | 7.65% | 16.72% | 0.38 | 1.21 | −33.72% | 3.85 | 0.19% | EW5 | 8.11% | 0.53 | −26.19% | **FAIL** |
| FX_TREND_200 | −4.07% | 8.52% | −0.45 | −1.42 | −38.58% | 16.12 | 0.48% | EW7_FX long | 0.21% | 0.08 | −9.53% | **FAIL** |
| SPY_BUYHOLD | 14.44% | 18.23% | 0.70 | 2.21 | −33.72% | 0 | 0 | — | | | | |

In-sample (start .. 2016) for reference: GTAA Sharpe 0.41 (EW5 0.25), SECTOR_MOM 0.79 (EW9 0.52), DUAL_MOM 0.63 (EW5 0.40), FX_TREND 0.24 (EW7 −0.12). Three of the four beat their benchmark in-sample. None does out-of-sample.

## Checklist (OOS)

| check | GTAA_10M | SECTOR_MOM_3 | DUAL_MOM | FX_TREND_200 |
|---|---|---|---|---|
| Sharpe > 0.5 | N (0.50, misses by a hair) | N (0.28) | N (0.38) | N (−0.45) |
| Sharpe > matching benchmark | N (0.50 vs 0.53) | N (0.28 vs 0.66) | N (0.38 vs 0.53) | N (−0.45 vs 0.08) |
| both OOS halves > 0 | Y (+41.2%, +22.8%) | Y (+62.3%, +3.7%) | Y (+65.0%, +25.5%) | N (−20.4%, −17.9%) |
| > 50% of years positive | Y (8/10) | Y (6/10) | Y (8/10) | N (3/10) |
| max DD ≥ benchmark's | Y (−8.9% vs −26.2%) | Y (−21.8% vs −36.7%) | N (−33.7% vs −26.2%) | N (−38.6% vs −9.5%) |
| ex-best-year Sharpe > bench | N (2022 removed: 0.66 vs 0.74) | N (2020: 0.17 vs 0.80) | N (2024: 0.30 vs 0.55) | N (2022: −0.63 vs 0.13) |
| worst OOS year | 2022 −5.2% | 2022 −10.1% | 2022 −18.1% | 2024 −14.6% |
| time with any cash / avg cash | 82% / 32% | 17% / 17% (all-or-nothing) | 0% (defensive asset is IEF) | n/a |
| **result** | **FAIL** | **FAIL** | **FAIL** | **FAIL** |

FX_TREND_200 leg split (simple sums of daily leg returns): IS long +3.1%, short +21.5%; OOS long −19.6%, short −14.3%. Both legs lose OOS.

## Honest paragraph

All four fail. GTAA_10M does what it was designed to do: it cut the OOS drawdown from −26% to −9% at about a third of the benchmark's volatility. But its Sharpe (0.50) is no better than simply holding the five ETFs (0.53), and most of its edge is the single year 2022. SECTOR_MOM_3 and DUAL_MOM looked good before 2017 (Sharpe 0.79 and 0.63 vs 0.52 and 0.40) and lost that edge after publication. Both lagged in the whipsaw years (2019, 2023), and DUAL_MOM took the full 2022 equity and bond drawdown because its defensive asset, IEF, fell too. FX_TREND_200 lost money in 7 of 10 OOS years on both the long and short legs, with turnover of about 16×/yr. Carry is excluded, which could move the FX result either way. On this evidence, none of these rules beats a cheap always-invested mix after 2017 on a risk-adjusted basis. GTAA is the only one with a defensible use: as a drawdown-reduction tool, not a return enhancer.

Limitations: yfinance adjusted data (dividend adjustment, occasional bad prints: e.g. ~17% one-day EURUSD/USDJPY moves on 2008-12-08, in-sample only, left as-is); closed ETFs are absent (mild survivorship); FX carry/swap not modelled; taxes ignored; no slippage beyond the flat bps cost model; Sharpe uses BIL/SHY as the risk-free rate. Implementation notes: EW5 for DUAL_MOM (start 2003) equal-weights only the members with ≥ 300 days of history, so DBC and VNQ join in 2007 and 2005; the incomplete 2026-11-28 FX quote was dropped. No variants, no Round 2.
