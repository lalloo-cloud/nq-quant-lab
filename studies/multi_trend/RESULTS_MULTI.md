# RESULTS_MULTI — diversified TSMOM, 19 CME futures, daily

Pre-registration: PREREG_MULTI.md (unchanged). Code: multi_download.py, multi_test.py. Full output: results_multi.txt.
Data: Databento GLBX.MDP3 ohlcv-1d, `X.v.0` continuous. 2010-06-07 → 2026-11-25. Databento cost $0.92. All 19 symbols loaded (RTY from 2017-07). 1,638 roll days zeroed. First weights 2011-05-30 (252-obs eligibility). IS = to 2018-12, OOS = 2019-01 onward. All figures are net of costs.

Data-handling notes (not strategy changes):
- The available start is 2010-06-06, not 2010-06-01.
- Databento daily bars are UTC days. The UTC-Sunday 1–2h stub bars were dropped, so that hour falls into Monday's return. Otherwise "252 days" would be about 10 months and the weekly rebalance would land on Sunday.

| Strategy | IS SR | OOS ret | OOS vol | OOS SR | OOS t | OOS maxDD | OOS H1 / H2 SR | ALL SR | lev | turn/yr | corr ES (OOS) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| TSMOM_12M | +0.42 | +4.3% | 11.0% | +0.39 | +1.11 | -23.3% | +1.11 / -0.34 | +0.41 | 2.8 | 27 | +0.02 |
| TSMOM_BLEND | +0.06 | +2.4% | 11.1% | +0.21 | +0.60 | -23.3% | +0.72 / -0.32 | +0.14 | 2.5 | 62 | -0.14 |
| TREND_SMA | +0.04 | +2.0% | 11.1% | +0.18 | +0.52 | -31.2% | +0.84 / -0.51 | +0.11 | 2.8 | 37 | -0.12 |
| EQUAL_WEIGHT_LONG | -0.22 | +1.0% | 11.1% | +0.09 | +0.26 | -26.1% | +0.13 / +0.05 | -0.06 | 2.1 | 6 | +0.58 |
| ES_BUY_HOLD | +0.68 | +12.8% | 18.7% | +0.69 | +1.96 | -34.1% | +0.57 / +0.88 | +0.68 | 1.0 | 0 | +1.00 |

## Verdict against the pass bar
- Breadth: 3/3 variants have positive OOS Sharpe (OK).
- All three beat EQUAL_WEIGHT_LONG on OOS Sharpe (OK).
- **OOS Sharpe > 0.5 and t > 2: all three FAIL.** The best is TSMOM_12M at SR 0.39, t 1.11.
- Positive in both halves: IS and OOS are both positive for all three. Each half of the OOS period is not: the 2023–2026 half is negative for all three.

**No variant passes. Verdict: no edge.**

## Honest paragraph
Trend following on this universe made money, but not enough to count as an edge. TSMOM_12M was the best variant, with Sharpe about 0.4 in both IS and OOS, near-zero correlation to ES, and positive contributions from five of six asset classes OOS. A t-stat of about 1.1 per period (1.6 over 15 years) cannot be told apart from noise. Nearly all the OOS gain came in 2020 and 2022, the two big trend years. Since 2023 all three variants have lost money, with drawdowns of 23–31%. The faster variants (BLEND, SMA) trade 1.5–2.5x more and are close to zero in-sample. Beating EQUAL_WEIGHT_LONG is a low bar here: inverse-vol long-everything had a Sharpe near zero over this period. ES buy-and-hold had a higher Sharpe than every trend variant. One possible bias is that the costs assumed are conservative and no collateral yield is credited. That would understate absolute returns, but it does not change the Sharpe/t conclusion. Per the pre-registration, nothing further is tried: no new variants, lookbacks or sign flips.
