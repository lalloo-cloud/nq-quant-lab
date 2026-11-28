# PREREG — NQ/ES daily relative value (trials 6–8 of 12)

Written 2026-11-28 BEFORE any code touches real data. Nothing below is changed after results are seen.

## Data
- `data\NQ_1m.csv`, `data\ES_1m.csv` (Databento, `.v.0` = volume-based front month for BOTH, same convention). Loaded via `harness.load_1m` (ET).
- Daily close = close of the 15:59 ET bar. A session is valid only if its first RTH bar is 09:30 and last is 15:59 (same filter as `overnight_test.py`). Dates are kept only where BOTH NQ and ES are valid (inner join).
- instrument_id of the 15:59 bar identifies the contract.

## Roll handling (no lookahead on prices)
- Roll day = a kept date where NQ or ES close instrument_id differs from the previous kept date.
- Continuous log price per leg = cumulative sum of close-to-close log returns, with the return set to 0 on roll days (no roll gap enters the signal).
- No entries on roll days. A position open into a roll is closed at the close of the last day before the roll (roll schedule is known in advance). No P&L is ever computed across two different contracts. No entry on the day before a roll (it would be a zero-length trade). (Clarification added before first run.)

## Signal
- s_t = logNQ_cont_t − logES_cont_t.
- z_t = (s_t − mean(s_{t−59..t})) / std(s_{t−59..t}, ddof=1), fixed 60-day window, uses only closes up to t.
- Entry/exit decisions at close t, executed at close t prices (futures trade past 16:00; $19 covers slippage).

## Trade construction
- z > +threshold: short 1 NQ / long N ES (side = −1 on NQ). z < −threshold: long 1 NQ / short N ES.
- N = max(1, round(NQ_close·20 / (ES_close·50))) at entry, fixed for the trade.
- P&L = NQsign·ΔNQ·20 + ESsign·N·ΔES·50. Cost = $19·(1+N) per trade, charged at exit.
- One position at a time. No re-entry on the exit day (next entry earliest at following close).
- Holding days count kept trading dates.

## Variants (exactly 3)
1. **RV_2**: |z| > 2 entry, exit after 5 trading days.
2. **RV_2_EXIT0**: |z| > 2 entry, exit at first close where z has crossed 0 (z·entry_sign ≤ 0) or after 10 trading days, whichever first.
3. **RV_3**: |z| > 3 entry, exit after 5 trading days.

## Metrics (harness style)
ALL / IN-SAMPLE / OUT-OF-SAMPLE: n trades, net $, avg/trade, win %, PF, t (per-trade), Sharpe (daily mark-to-market P&L incl. flat days, ×√252), max DD (daily MTM equity). Net $ by calendar year (daily MTM). Pearson correlation of daily MTM P&L vs NQ daily close-to-close return (same-contract days).
Split = median kept date. Trades assigned to a half by entry date.

## Pass bar (ALL must hold)
1. OUT-OF-SAMPLE per-trade t > 3 after costs.
2. Net $ > 0 in BOTH halves.
3. Net $ > 0 in more than half of calendar years with trading activity.
4. Not hidden beta: |corr(daily P&L, NQ daily return)| ≤ 0.30.

Anything else = no edge. No tuning, no sign flips, no extra variants. If one passes: stop and report, no trader.
