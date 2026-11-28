# PREREG_GAPCONT — CME opening-gap CONTINUATION

Written 2026-11-28 before any continuation-specific code runs. Never edited afterwards.

## Why this family exists (and why DEV is contaminated)
PREREG_GAP Round 0 found that the mirror level M = open + G (gap-continuation side) is touched more than the gap level L in the first hour (NWOG 0.41 vs 0.20, DWOG 0.58 vs 0.39; the only Bonferroni-significant results). The Round 1 mirror controls (= variant C1 below) were already seen on DEV: NWOG +$12,940 t=1.17, DWOG +$11,391 t=1.67.
So the hypothesis was generated on DEV. DEV results here are a GATE only. The decisive evidence is the sealed HOLD-OUT (D >= 2023-12-01), never seen by any family, opened once and logged in HOLDOUT_LOG.md.
Trial count before this family: ~18 + 644 + 4 + 6 = ~672 rules.

## Events
Identical to PREREG_GAP.md (same code, `gap_lib.build_events`): NQ NWOG |G| >= 15, DWOG |G| >= 8; ES NWOG >= 6, DWOG >= 3.25; same timing/roll/empty skips; same window (post bar to the last bar before the next 09:30 ET).

## Trades (1 contract, $19 round trip, entry at the post bar open, direction = sign(G), i.e. WITH the gap)
Stop = L (the gap level, |G| from entry). Fill rules identical to `gap_lib.sim` (stop first if both stop and target are in one bar; open beyond a level exits at the open).
- C1 MIRROR: target M, time exit at close of last window bar.
- C2 MIRROR_1H: target M, time exit at close of the last bar starting before open + 60 min.
- C3 HOLD_1H: no target, time exit at open + 60 min (as C2).
- C4 RUN: no target, time exit at close of last window bar.
Variants: {NWOG, DWOG} × {C1, C2, C3, C4} = 8. Nothing else.

## DEV pass bar (2015-01-01..2023-11-30), all required
1. net > 0 after costs, per-trade t > 2.73 (two-sided 5% Bonferroni over 8).
2. net > 0 in H1 (..2019-06-30) and H2 (2019-07-01..).
3. net > 0 in >= 5 of the 9 years 2015..2023.
4. Not beta: net > 0 on gap-up (long) trades AND on gap-down (short) trades separately.
5. ES, same rule, ES thresholds: net > 0 and t > 2.

## HOLD-OUT (D >= 2023-12-01 to end of data), only for variants passing ALL DEV stages, run ONCE
Pass: NQ net > 0 after costs, t > 2, AND net > 0 on long and short sides separately. ES hold-out reported, not required.
If several variants pass DEV, all are run in that one hold-out session; each must pass on its own. Logged in HOLDOUT_LOG.md (a trial against the shared hold-out).
Only a hold-out pass leads to PAPER_SPEC_GAPCONT.md (forward-only). No live code.

## Correctness checks (in code, must pass before any real-data run)
- gapc_tests.py: unit tests of the simulator for long/short, stop/target/time, same-bar stop-first, open-through-level exits, and the 60-min cut-off index.
- Assert entry index = post bar, all exit indices in [post, end), and the 60-min cut-off <= end.
- Assert hold-out outcomes are never computed unless `--holdout` is passed and no marker file exists.
No variants added, no thresholds/exits changed, no sign flips after results.
