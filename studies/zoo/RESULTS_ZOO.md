# RESULTS_ZOO — feature zoo, family-wise controlled

Pre-registration: `PREREG_ZOO.md` (unchanged since it was written). Code: `zoo_lib.py`, `zoo_insample.py`. Full numbers: `results_zoo.txt`.

## What was tested
- **N = 644**: 4 targets (ON, ID, CC1, CC5) × 2 directions × 80 single-feature bins = 640 conditional rules (104 of them decoys), plus 4 ALWAYS_LONG nulls.
- FOMC flag skipped because there was no FOMC date file to check against.
- In-sample NQ data ran 2015-01-02 to 2023-11-30, 2,227 valid sessions.
- 604 of the 640 rules had n ≥ 150. The 36 that fell short were HOL PRE/POST, QOPEX, December, and for CC5 also March/June/September.
- Inference used 2,000 permutations of the label rows in 20-session blocks.

## Decoys
| | value |
|---|---|
| Decoys eligible | 104 / 104 |
| Decoys with marginal p < 0.05 | 3.8 % (limit 10 %) |
| Decoys with family p < 0.05 | 0 |
| Best decoy rank by \|t\| | #16 of 604 (CC1 SHORT DIGSUM=1, t = −2.73) |
| Median decoy rank | 266 of 604 |
| Non-decoy rules with marginal p < 0.05 | 7.4 % |

The decoys behaved like noise, so the procedure is valid.

## Survivors at each stage
| Stage | Survivors |
|---|---|
| In-sample family-wise p < 0.05 | **0** (best: ON SHORT RV20_T=T2, t = −3.58, p_fw = 0.61) |
| BH-FDR q < 0.05 (q < 0.10) | 0 (0); min q = 0.625 |
| ES replication | not run (nothing to replicate) |
| Hold-out | **not opened** |

Under the null, the largest \|t\| across the 604 rules had median 3.68, 95th percentile 4.58 and 99th percentile 5.13. No observed rule beat the median of that null.

## Honest paragraph
Across 640 single-feature conditional rules on NQ, the strongest in-sample result is weaker than the typical best result from data with the labels shuffled. The top rule's \|t\| of 3.58 sits below the null's median maximum of 3.68. No rule comes close to family-wise significance, and none passes FDR control. Non-decoy features pass the marginal 5 % test at 7.4 % against 3.8 % for decoys. That is a small excess, and it comes from mirror-image LONG/SHORT pairs on a few bins (mid-tercile realised vol, mid close position, Mondays, July). It is consistent with drift being spread unevenly across bins, not with a tradable edge. Even the unconditional nulls are weak in-sample: overnight long t = 1.22, CC5 long t = 2.14 (HAC), which is beta. The ES replication and the hold-out were therefore never run, and the 2023-12 to 2026-11 hold-out is still untouched for any future pre-registered family. Including this family, about 18 + 644 rules have now been tested with no edge found.

**Verdict: no edge.** Stopping here as pre-registered. No new rules, features or targets added.
