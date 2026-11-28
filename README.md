# Pre-registered tests of quant strategies on NQ/ES and other markets: a negative-results lab

This repo tests 12 families of trading ideas: intraday momentum, 1-minute scalping, overnight drift, NQ/ES relative value, a 644-rule feature zoo, opening-path clustering, an adaptive expert ensemble, EMA(200) touches, CME opening gaps (fade and continuation), diversified futures trend following, and four published ETF/FX tactical strategies. Most use NQ and ES futures from 2015 to 2026. Each family was pre-registered before any data was touched. Trials were counted, and each family was checked against permutation nulls, decoy features, placebo or mirror controls, walk-forward validation, and (where the plan called for it) replication on ES, all net of realistic costs. **No strategy survived costs and validation.** The sealed hold-out was never opened, because nothing reached it. A carefully documented "no" is useful: it shows how easily popular ideas (gap fills, EMA bounces, intraday momentum, scalping, tactical ETF rotation) look good on a chart yet do no better than placebo controls, and the test harness can be reused to check the next idea the same way.

## Method

- **Pre-registration.** Each family has a `PREREG_*.md` file, written before the relevant data was loaded and never edited afterwards. Rules, variants, pass bars, costs and the stopping rule are fixed in advance. Deviations (e.g. data start dates, bug-fix re-runs) are disclosed in the matching `RESULTS_*.md` file.
- **Trial counting.** Every variant counts as a trial, including ones that failed. Follow-up ideas (ADAPT v2, gap continuation, the EMA broad search) are logged as new post-hoc trials, not as fixes to the old ones. The running count is in `studies/relval/RESULTS.md` and `RESULTS_ZOO.md` (about 18 + 644 rules at that point, before the later families).
- **Family-wise permutation nulls.** Block-permutation of labels/outcomes. The max-|t| null distribution is used across all rules in a family (zoo, 2,000 permutations), plus BH-FDR and Bonferroni where pre-registered.
- **Decoy features.** Features built to carry no information are mixed into the zoo (104 decoys) and into path clustering (shape-destroyed decoys). They check that the pipeline itself does not produce false "edges".
- **Placebo / mirror controls.** EMA(200) is compared against EMA 150/175/225/250. Gap levels are compared against a mirror level set the same distance on the other side of the open. Systems are compared with ALWAYS_LONG, buy-and-hold and equal-weight benchmarks.
- **Walk-forward validation.** ML models and the clustering are refit on past data only, with embargoes. Lookahead is checked by truncation/perturbation asserts.
- **Sealed hold-out.** For the NQ/ES families, 2023-12 → 2026-11 (ADAPT: 2023-01 → 2026-11) is held back and only opened if a variant passes every development stage. **No variant got that far, so it has never been opened.**
- **Replication on ES.** Required before the hold-out, for NQ results that pass in development.
- **Costs.** $19 round trip per NQ contract (both legs on two-leg trades). NQ is $20/pt and ES $50/pt. ETFs are charged 5 bps × turnover and FX 3 bps × turnover.
- **Harness self-check.** `common/make_synthetic.py` generates pure noise, which must yield nothing, and data with a planted edge, which must be found.

## Results

All numbers are copied from the `RESULTS_*.md` files in each study folder. "DEV" means the development period. It is out-of-sample only where the method is walk-forward or a defined OOS split, which the table states for each row.

| Family | Idea | Trials | Best number (sample) | Verdict |
|---|---|---|---|---|
| momentum | Intraday Gao momentum, ± VWAP filter, NQ | 2 | OOS t = −2.15 (MOM_VWAP); MOM −2.26 | No edge |
| scalping | 1-min MOM5/REV5/VWAPFADE × 5/15/30 m, NQ | 9 | gross ≈ 0 pt/trade vs 0.95 pt break-even; all t < −2 | Dead |
| overnight | Overnight drift, 5 variants, NQ | 5 | best OOS t = 1.72 (ON_SMA200), which is beta | No edge |
| relval | NQ/ES log-ratio z-score mean reversion | 3 | RV_3 OOS t = 1.46 on **10 OOS trades** (17 total) ⚠ low power | Fail |
| zoo | Single-feature conditional rules × 4 targets × 2 directions, NQ | 644 (104 decoys) | in-sample only: best \|t\| = 3.58, family-wise p = 0.61 (below the null's median max of 3.68) | No edge; hold-out not opened |
| path | Opening-path k-means day types (walk-forward 2018–2023-11) | 2 real + 2 decoy | REAL_60: 33 trades, net −$17, t 0.00; REAL_90 never traded ⚠ low power | No edge |
| adapt | Fixed-share Hedge over 11 experts, NQ daily (walk-forward DEV 2014–2022) | 2 (v1, post-hoc v2) | v2 Sharpe 0.60, t 1.81 (bar: > 0.6, t > 2.5); v1 Sharpe 0.40, t 1.21 | No edge |
| ema | EMA(200) touch: event study, 6 fade rules, 3 walk-forward ML, then broad search | 6 + 3, plus 122,148 rule configs + 144 ML configs | rules: best t = −0.92 (60m 1R); ML 15m −$17.48/trade (t −0.58); the single search survivor (train t 3.12) made −$41.6/trade in validation | No edge |
| gap (fade) | NWOG/DWOG gap-fill fades + walk-forward ML | 4 + 2 | NWOG_EXTENSION DEV +$3,298, t 0.31 (n = 111); gap touched *less* often than mirror ⚠ low power | No edge |
| gap (continuation) | Trade with the gap, stop at gap level (post-hoc, from same DEV data) | 8 | NWOG_C2_MIRROR_1H DEV t = 2.65 vs 2.73 required; ES t = 1.02 ⚠ low power, idea not independent of data | No edge (not proven); most promising |
| multi_trend | TSMOM / SMA trend, 19 CME futures, OOS 2019→ | 3 | TSMOM_12M OOS Sharpe 0.39, t 1.11 (ES buy-hold 0.69) | No edge |
| etf_fx | GTAA 10M, sector momentum, dual momentum, FX trend, OOS 2017→ | 4 | GTAA_10M OOS Sharpe 0.50, t 1.57 vs EW5 benchmark 0.53 | All fail |

⚠ marks results with few trades or events, where even a true effect of moderate size could fail to show. "Failed the bar" there means "not shown", not "shown to be absent".

`studies/relval/RESULTS.md` also notes that one budgeted early trial (row 5) could not be identified from the result files. It is reported, not guessed.

## What this does and doesn't show

It shows that these specific, pre-registered rules, on this data and with these costs, did not beat noise or placebo controls. It does **not** show that no edge exists anywhere. Limitations:

- **Narrow instrument set.** Most work is on NQ, with ES used for replication. The multi-market and ETF/FX families widen this only a little.
- **One period.** 2015–2026 for the intraday work (2010–2026 daily, ETFs from inception). Other regimes may behave differently.
- **1-minute bars.** There is no order-book, tick or queue-position data, so nothing here speaks to HFT or market-making.
- **Retail cost assumptions.** A flat $19 RT and flat bps. Real slippage may be worse, and institutional costs may be better.
- **Survivorship.** The ETF universe uses currently listed, yfinance-adjusted funds. Closed ETFs are missing, and the data has occasional bad prints.
- **FX carry/swap is not modelled.** This could move the FX trend result either way.
- **Low power** in the families flagged ⚠ above.
- No taxes, no collateral yield on futures margin.

## Forward test (paper only)

`forward_test/` runs a **paper-only** overnight forward test on NQ from 2026-11-25. There is no broker and no orders. It tracks two frozen benchmark rules, ON_LONG (always long overnight, the null) and ON_SMA200, and appends results to a log. Both rules **failed** the backtest bar. They are monitored as benchmarks, are **not recommended trades**, and do not count as new trials. Rules are hash-locked and new rules must be dated in `PREREG_FORWARD.md` first. `forward_trades_snapshot.csv` is a copy of the live paper log at the time of this commit.

## How to reproduce

**The market data is not included.** Databento and Yahoo data are licensed to the user who downloads them and may not be redistributed. You need your own copy.

1. Python 3.12 (developed on 3.12.10).
2. `pip install -r requirements.txt` (pandas, numpy, scikit-learn, databento, yfinance).
3. Get a Databento API key at databento.com and set it as an environment variable. **Never put it in code.**
   - PowerShell (session): `$env:DATABENTO_API_KEY="<your key>"`
   - bash: `export DATABENTO_API_KEY=<your key>`
   - Download scripts print the cost first and only buy with `--yes`.
4. Expected data layout (relative to the repo root, all git-ignored):
   ```
   data/NQ_1m.csv, data/ES_1m.csv      # common/download_databento.py (GLBX.MDP3 ohlcv-1m, continuous)
   data/NQ_daily.csv, data/ES_daily.csv # common/download_yahoo.py
   data_adapt/NQ_1d.csv, ES_1d.csv      # studies/adapt/adapt_fetch.py
   data_multi/                          # studies/multi_trend/multi_download.py
   data_etf/                            # studies/etf_fx/etf_lib.py (yfinance cache)
   ```
5. Run every script **from the repo root**, with `common/` on the import path:
   ```
   $env:PYTHONPATH="common"            # bash: export PYTHONPATH=common
   py common/make_synthetic.py data_fake/noise_1m.csv 0     # sanity check: must find nothing
   py common/harness.py data/NQ_1m.csv                      # momentum
   py studies/scalping/scalp_test.py data/NQ_1m.csv
   py studies/overnight/overnight_test.py data/NQ_1m.csv
   py studies/relval/relval_test.py
   py studies/zoo/zoo_insample.py
   py studies/path/path_test.py
   py studies/adapt/adapt_fetch.py ; py studies/adapt/adapt_test.py
   py studies/ema/ema_study.py ; py studies/ema/ema_search.py
   py studies/gap/gap_study.py
   py studies/multi_trend/multi_download.py ; py studies/multi_trend/multi_test.py
   py studies/etf_fx/etf_test.py
   ```
   Check each script's docstring for its exact arguments. Caches (`*_cache/`) are created on first run.

## Disclaimer

Research only. **Not financial advice.** Nothing here is a recommendation to trade, and no performance is claimed. Backtest and paper-trading results are hypothetical, and past results do not predict future ones. Futures trading carries substantial risk of loss.

## History

Before this lab, a series of private trading bots (PQ1–PQ8) was built. When audited, they were found to have no statistical edge, which led to this pre-registered approach. Their code is not included.

## License

MIT. See `LICENSE`.
