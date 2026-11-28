# PREREG_FORWARD — paper forward test registry

Append-only. Each rule is date-stamped when it goes live and is never edited afterwards
(forward_test.py hashes rule source in logs\rule_hashes.json and aborts on any change).
To add a rule: add a dated entry here FIRST, then add the function to rules.py.

Common trade definition: signal at the 15:59 ET close of a full RTH session (09:30–15:59 bars present),
enter at that close, exit at the next 09:30 ET open. 1 NQ contract, $20/pt, $19 round trip.
Skipped (logged, no P&L): roll overnight (instrument_id at entry ≠ at exit), incomplete/missing session,
gap > 4 calendar days to the next open. Forward window starts 2026-11-25 (nothing seen in the backtest counts).

Context: both rules FAILED the backtest pass bar (results_overnight.txt; ON_SMA200 best OOS t = 1.72).
This forward test is for monitoring only and does not count as a new trial.

## Rules

### 2026-11-28 — ON_LONG (null)
Position = 1 every night.

### 2026-11-28 — ON_SMA200
Position = 1 if the 15:59 close > mean of the last 200 daily 15:59 closes of full sessions (including today), else 0.
Fewer than 200 sessions → 0.
