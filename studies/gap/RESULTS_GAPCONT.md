# RESULTS_GAPCONT — CME opening-gap continuation

- **Pre-registration:** `PREREG_GAPCONT.md` (unchanged since it was written).
- **Code:** `gapc_lib.py`, `gapc_study.py`, `gapc_tests.py` (unit tests pass). Events come from `gap_lib.py`.
- **Output:** `results_gapcont.txt` has every number.
- **Trade:** enter with the gap at the 18:00 open, stop at the gap level L. $19 per trade, 1 contract.
- **Period:** DEV 2015-01 to 2023-11.
- **Sanity check:** C1 matches the PREREG_GAP mirror controls to the dollar (+12,940 / +11,391).

## DEV gate (NQ, with ES replication)
| Variant | n | net $ | t (need > 2.73) | H1 / H2 | yrs > 0 | long / short net | ES net (t, need > 2) | Result |
|---|---|---|---|---|---|---|---|---|
| NWOG_C1_MIRROR | 130 | 12,940 | 1.17 | + / + | 6/9 | 7,844 / 5,096 | −2,296 (−0.25) | FAIL |
| NWOG_C2_MIRROR_1H | 130 | 18,090 | **2.65** | + / + | 7/9 | 6,629 / 11,461 | 5,216 (1.02) | FAIL |
| NWOG_C3_HOLD_1H | 130 | 23,980 | 2.56 | + / + | 6/9 | 8,384 / 15,596 | 7,966 (1.25) | FAIL |
| NWOG_C4_RUN | 130 | 7,720 | 0.47 | + / + | 6/9 | 2,934 / 4,786 | −1,358 (−0.10) | FAIL |
| DWOG_C1_MIRROR | 176 | 11,391 | 1.67 | + / + | 7/9 | 2,958 / 8,433 | 4,492 (1.11) | FAIL |
| DWOG_C2_MIRROR_1H | 176 | 10,191 | 1.97 | + / + | 8/9 | 3,623 / 6,568 | 5,067 (1.62) | FAIL |
| DWOG_C3_HOLD_1H | 176 | 15,461 | 1.82 | + / + | 6/9 | 7,698 / 7,763 | 1,980 (0.52) | FAIL |
| DWOG_C4_RUN | 176 | 21,061 | 1.15 | − / + | 4/9 | 21,518 / −457 | 9,654 (0.99) | FAIL |

Every variant failed the t-test, and every variant failed the ES test. **No variant passed, so the hold-out was not opened.**

## Verdict: no edge (not proven). Still the most promising thing found in this project.

## Honest paragraph
All 8 continuation variants made money on NQ in development, and the 1-hour versions were positive on ES too. That is a much better picture than any earlier family. It still falls short of the bar set before the test. The best variant, NWOG_C2_MIRROR_1H, reached t = 2.65 against a required 2.73, and ES only reached t = 1.02. The 8 variants are largely the same trade with different exits, so their agreement is not 8 independent confirmations. The idea also came from this same development data, which means even a pass here would have been weak evidence. Lowering the bar now, or picking the best of the 8, would be exactly the curve-fitting this lab is built to prevent. The honest next step does not use up the sealed hold-out. Paper-trade two variants forward from today, NWOG_C2_MIRROR_1H and DWOG_C2_MIRROR_1H, with the rules frozen, for about a year (roughly 50 weekly and 60 to 100 daily signals). Then check whether they hold up on data nobody has seen. The 2023-12 to 2026-11 hold-out stays sealed.
