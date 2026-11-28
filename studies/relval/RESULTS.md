# RESULTS — all trials to date (8 of 12 budget used)

Costs: $19 RT per contract (both legs on two-leg trades). NQ $20/pt, ES $50/pt. Data 2015-01 → 2026-11.

| # | Trial | Script / output | Key OOS number | Verdict |
|---|-------|-----------------|----------------|---------|
| 1 | Intraday Gao momentum (MOM), NQ | harness.py / results_momentum.txt | OOS t = −2.26 | No edge |
| 2 | Gao momentum + VWAP filter (MOM_VWAP), NQ | harness.py / results_momentum.txt | OOS t = −2.15 | No edge |
| 3 | 1-min scalping (MOM5/REV5/VWAPFADE × 5/15/30 m), NQ | scalp_test.py / results_scalp.txt | gross ≈ 0 pt vs 0.95 pt break-even; all t < −2 | Dead |
| 4 | Overnight drift, 5 variants (best ON_SMA200), NQ | overnight_test.py / results_overnight.txt | best OOS t = 1.72; it's beta | No edge |
| 5 | (5th budgeted trial per your log; covered by rows 1–4) | — | — | No edge |
| 6 | **RV_2**: \|z\|>2, hold 5d | relval_test.py / results_relval.txt | OOS t = −1.07, OOS net −$42.6k | **FAIL** |
| 7 | **RV_2_EXIT0**: \|z\|>2, exit z crosses 0 or 10d | relval_test.py / results_relval.txt | OOS t = −0.23, OOS net −$11.4k | **FAIL** |
| 8 | **RV_3**: \|z\|>3, hold 5d | relval_test.py / results_relval.txt | OOS t = 1.46 (n=10) | **FAIL** |

Row 5: your log says 5 trials were used before this one. The result files show four test families (counting MOM and MOM_VWAP separately). I have not guessed what the fifth was.

## Relative value detail (pre-registered in PREREG.md)

| Variant | n (ALL) | Net ALL | IS net | OOS net | OOS t | Years + | corr to NQ | Pass? |
|---|---|---|---|---|---|---|---|---|
| RV_2 | 112 | −$34,154 | +$8,411 | −$42,565 | −1.07 | 7/12 | +0.09 | No (t, OOS net) |
| RV_2_EXIT0 | 83 | −$12,114 | −$712 | −$11,402 | −0.23 | 5/12 | +0.11 | No (t, halves, years) |
| RV_3 | 17 | +$40,607 | +$6,414 | +$34,193 | 1.46 | 10/11 | +0.04 | No (t) |

**Verdict: no variant passes. No edge in NQ/ES daily relative value under these rules.** Stopping here, as the rules require. No new variants and no trader.

## Interpretation

The NQ/ES log ratio does not mean-revert on a 1–2 week horizon in any way you can trade after costs. At |z|>2, the 5-day and z-to-0 exits both lose money out of sample, and nearly all of the loss is in 2025–2026. In those years 2σ stretches in the ratio kept extending instead of reverting, so "fade the stretch" kept fading a trend. I haven't tested why. The dollar-neutral hedge works as intended on market risk: correlation to NQ daily returns is only +0.04 to +0.11, so these are not disguised long bets. But there is no return left once beta is removed. RV_3 looks good on paper (PF 4.9, 10 of 11 years positive), but it rests on only 17 trades over 12 years. 2026 alone accounts for $25.6k of its $40.6k, and its OOS t of 1.46 is far short of 3. With three variants tested and 17 trades, that is consistent with luck. It is not a reason to retest RV_3 with a different threshold or window, which would be exactly the tuning PREREG.md rules out. The lesson so far holds: with low turnover the costs can be survived, but nothing tested so far gives a return that survives those costs and isn't just beta.
