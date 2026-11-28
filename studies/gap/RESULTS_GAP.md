# RESULTS_GAP — CME opening gaps (NWOG / DWOG)

- **Pre-registration:** `PREREG_GAP.md` (unchanged since it was written).
- **Code:** `gap_lib.py`, `gap_study.py`.
- **Outputs:** `results_gap.txt` has every number. `gap_events.csv` is the catalogue; hold-out outcome columns are blank because the hold-out was never opened.
- **Period:** DEV only, 2015-01 to 2023-11. Costs $19 per trade.

## Events (NQ, DEV, after filters)
| | NWOG | DWOG |
|---|---|---|
| Kept events | 130 | 176 |
| Median \|G\| | 29.9 pts | 13.8 pts |
| Median \|G\|/ATR14 | 0.135 | 0.055 |
| Skipped (whole sample): timing / roll / too small | 88 / 15 / 291 | 289 / 28 / 1,770 |

ES kept 109 NWOG and 107 DWOG events in DEV, using thresholds of 6 and 3.25 pts (the same multiple of cost as on NQ).

## Round 0 — touch rates, real level L vs mirror M (cumulative from the open)
| Type | Bucket | P(L) | P(M) | L − M | p (perm) | p (Bonf ×8) |
|---|---|---|---|---|---|---|
| NWOG | 60 min | 0.20 | 0.41 | −0.21 | 0.001 | **0.008** |
| NWOG | to 03:00 | 0.45 | 0.59 | −0.14 | 0.037 | 0.29 |
| NWOG | to 08:00 | 0.54 | 0.69 | −0.15 | 0.028 | 0.22 |
| NWOG | to 09:30 | 0.57 | 0.72 | −0.15 | 0.024 | 0.19 |
| DWOG | 60 min | 0.39 | 0.58 | −0.19 | 0.002 | **0.014** |
| DWOG | to 03:00 | 0.68 | 0.81 | −0.14 | 0.007 | 0.053 |
| DWOG | to 08:00 | 0.77 | 0.85 | −0.09 | 0.062 | 0.49 |
| DWOG | to 09:30 | 0.79 | 0.87 | −0.08 | 0.076 | 0.61 |

The gap level is **never** touched more often than its mirror. The only significant differences go the other way: in the first hour, price continues in the gap direction more often than it fills.

**Path (touched events)**
| | L: median extension away before touch | M: same | L: median minutes to touch | M: same |
|---|---|---|---|---|
| NWOG | 0.84 \|G\| | 0.39 \|G\| | 177 | 23 |
| DWOG | 1.04 \|G\| | 0.35 \|G\| | 61 | 13 |

**Failures (L not touched by 09:30)**
- NWOG: 43% of events were unfilled. Median run-away was 1.9 \|G\|, and half ran more than 2 \|G\|.
- DWOG: 21% were unfilled. Median run-away was 5.0 \|G\|, and 78% ran more than 2 \|G\|.
- Unfilled events had larger gaps in ATR terms and higher first-30-minute volume. The same is true at the mirror level.

## Round 1 — rules (NQ DEV), each next to its mirror control
| Variant | n | net $ | t | Control net $ | ES net $ (t) | Result |
|---|---|---|---|---|---|---|
| NWOG_IMMEDIATE | 130 | −17,880 | −1.61 | +12,940 | −1,846 (−0.20) | FAIL |
| NWOG_EXTENSION | 111 | +3,298 | 0.31 | −4,268 | +7,960 (1.12) | FAIL |
| DWOG_IMMEDIATE | 176 | −18,819 | −2.76 | +11,391 | −10,708 (−2.67) | FAIL |
| DWOG_EXTENSION | 160 | −12,022 | −2.69 | −111 | −2,112 (−0.59) | FAIL |

## Round 2 — ML, one shot (walk-forward 2018 to 2023-11, trade when P(fill) > 0.65)
| Variant | OOS events | Base fill rate | AUC NQ | AUC ES | Trades | net $ | t | Control net $ | Result |
|---|---|---|---|---|---|---|---|---|---|
| NWOG_ML | 120 | 0.60 | 0.568 | 0.541 | 30 | −12,345 | −4.61 | +11,205 | FAIL |
| DWOG_ML | 166 | 0.80 | 0.644 | 0.373 | 162 | −17,243 | −2.61 | +10,347 | FAIL |

Calibration on NQ is reasonable. DWOG predicted 0.73 → realised 0.74, and predicted 0.93 → realised 0.90. Predicting a fill works a little; trading it does not.

## Pass-bar checklist
| Stage | NWOG_IMM | NWOG_EXT | DWOG_IMM | DWOG_EXT | NWOG_ML | DWOG_ML |
|---|---|---|---|---|---|---|
| AUC > 0.55 | – | – | – | – | ✔ | ✔ |
| DEV net > 0 | ✘ | ✔ | ✘ | ✘ | ✘ | ✘ |
| t > 2.7 | ✘ | ✘ | ✘ | ✘ | ✘ | ✘ |
| both halves > 0 | ✘ | ✘ | ✘ | ✘ | ✘ | ✘ |
| most years > 0 | ✘ (2/9) | ✘ (3/9) | ✘ (2/9) | ✘ (1/9) | ✘ (0/6) | ✘ (1/6) |
| control ≤ ½ real | ✘ | ✔ | ✘ | ✘ | ✘ | ✘ |
| ES same sign, t > 2 | ✘ | ✘ | ✘ | ✘ | ✘ | ✘ |
| Hold-out | sealed | sealed | sealed | sealed | sealed | sealed |

No variant passed, so the hold-out was not opened, nothing was entered in `HOLDOUT_LOG.md`, and no `PAPER_SPEC_GAP.md` was written.

## Ten plain sentences
1. Gaps of the pre-registered size are uncommon on NQ: 130 weekly and 176 daily events in nine years, because most daily gaps are under 8 points.
2. What goes right: gaps really do get filled often by 09:30 (57% of weekly gaps, 79% of daily gaps), which is why the idea looks convincing on a chart.
3. What goes wrong: the mirror level, the same distance on the other side of the open, is touched even more often (72% and 87%). "Gaps fill" is mostly "price moves far enough overnight to reach any nearby level".
4. In the first hour the mirror wins by about 20 percentage points for both gap types. This is the only Bonferroni-significant result, and it says gaps tend to continue first, not fill.
5. Your "extends first, then comes back" observation is real: filled gaps first ran a median 0.84 |G| (weekly) and 1.04 |G| (daily) the wrong way.
6. That wrong-way run is exactly what stops the fade trades out. The immediate rules hit their stop in 56–61% of trades, against a target hit in 33–38%.
7. The mirror level is reached faster (median 13–23 minutes, against 61–177 for the gap) and with less adverse excursion, so the speed and path advantage is not on the gap's side.
8. When a gap fails, it fails big: unfilled daily gaps ran a median 5 |G| away. Unfilled events have bigger gaps relative to ATR and heavy first-30-minute volume, but the mirror shows the same signs, so these are "big-move days", not anything specific to gaps.
9. Gap size in ATR is the best predictor of a fill (the largest fifth of weekly gaps filled only 12% of the time). The ML model learned this (NQ AUC 0.64 daily, 0.57 weekly), but on ES the daily AUC was 0.37, and a good fill forecast still loses money because the stop is usually hit first.
10. Every fade rule was flat or losing after costs, and none replicated on ES. The only positive numbers belong to the mirror controls (trading with the gap). Those were not pre-registered, are not significant in Round 1 (t ≤ 1.7), and flipping to them now would be exactly the after-the-fact sign flip the rules forbid.

## Honest paragraph
Treated as a level, the CME opening gap is not a magnet. Across 306 NQ events it is touched less often, more slowly, and only after a bigger adverse move than a placebo level set the same distance on the other side of the open. Fading the gap therefore loses money: the stop sits at the mirror, and the mirror tends to be reached first. Waiting for the extension does not fix this, and picking the "likely fills" with gradient boosting does not either. The model ranks fill probability modestly well on NQ, but the trades it selects still lose, and its daily-gap ranking reversed on ES. The visible pattern of "it went away and came back to fill" is real, but it appears just as often for a level with no meaning. That is survivorship in how charts get remembered, not an edge. **Verdict: no edge.** The hold-out stays sealed for future families. Nothing was tuned, flipped or re-run to chase a result.

Two re-runs were made, both for bugs and neither after seeing a result. First, timestamps were read in the wrong unit, so no events were found at all; that was fixed. Second, `es_rel_size` was infinite when the counterpart's gap was exactly 0; that was fixed and the numbers did not change.
