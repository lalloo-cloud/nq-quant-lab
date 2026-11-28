# RESULTS_PATH — opening-path day-type clustering

Pre-registration: `PREREG_PATH.md` (unchanged since it was written). Code: `path_lib.py`, `path_test.py`. Full output: `results_path.txt`.
The test is NQ walk-forward with a yearly refit (k-means k=4 on 3 PCA components). The DEV period is 2018-01 to 2023-11, with 1,410 valid days. Permutation calibration used 1,000 block-shuffles of outcomes (the full number; no reduction was needed).

## DEV results (NQ, $19 RT, 1 contract)
| Variant | n trades | net $ | avg/trade | t | Sharpe | Cluster-fits traded (of 24) | perm p |
|---|---|---|---|---|---|---|---|
| REAL_60 | 33 | −17 | −0.5 | −0.00 | −0.00 | 1 (2023, long) | 0.776 |
| REAL_90 | 0 | 0 | — | 0.00 | 0.00 | 0 | 1.000 |
| DECOY_60 | 109 | −5,341 | −49.0 | −0.40 | −0.17 | 1 (2018, long) | 0.555 |
| DECOY_90 | 0 | 0 | — | 0.00 | 0.00 | 0 | 1.000 |
| ALWAYS_LONG_60 | 1,410 | 24,575 | 17.4 | 0.28 | 0.12 | — | — |
| ALWAYS_LONG_90 | 1,410 | 72,820 | 51.6 | 0.89 | 0.38 | — | — |

The permutation p-values are not informative. REAL_90 and DECOY_90 never traded, so their t is 0 by construction and the permutation p comes out as 1.000.

## Pass bar
| Stage | REAL_60 | REAL_90 |
|---|---|---|
| 1. DEV net>0, t>2.5, both halves>0, ≥4/6 yrs>0 | **FAIL** (net −$17, t 0.00, 0/6 yrs) | **FAIL** (no trades) |
| 2–4 (null, decoy, ES) | not run | not run |
| 5. Hold-out | **sealed, not opened** | **sealed, not opened** |

## Verdict: no edge.

## Honest paragraph
The opening shape carries no detectable information about the rest of the day. Over 6 yearly refits × 4 clusters × 2 windows, there were 48 REAL cluster leans. Only one cleared the pre-registered 1.5-standard-error bar: REAL_60, 2023 fit, one cluster, training t = +1.56. That cluster then went to 33 test trades and finished flat. Every other cluster's training mean rest-of-day return was within ±1.4 SE of zero, typically 1–9 bp against daily noise of about 100 bp. The decoys, which have the path shape destroyed, behave the same way: 1 of 48 leans traded, and lost a little. The REAL pipeline is indistinguishable from its decoy and from noise. The only thing between 10:30/11:00 and the close is the unconditional long drift (ALWAYS_LONG t = 0.28 and 0.89), which is beta and not significant either. The $19 cost was never the binding constraint; the signal was. Per the pre-registration, ES replication and the hold-out were not run. Nothing was tuned, added or re-run.
