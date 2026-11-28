# Paper forward test (NQ overnight) — NO broker, NO orders

Files: `forward_test.py` (runner), `rules.py` (registry), `PREREG_FORWARD.md` (dated rule log),
`logs\forward_trades.csv` (append-only trade log), `logs\rule_hashes.json` (frozen rule hashes).

## Run manually
```
py forward_test.py --dry-run     # cost estimate + would-be rows, writes nothing
py forward_test.py               # fetch new bars (if <= $1), append, log new trades, print summary
py forward_test.py --no-fetch    # evaluate existing data only
```
The API key is read only from the environment (`DATABENTO_API_KEY`) by the databento client. It is never printed.
To make it visible to a scheduled task, set it once at user level yourself, in your own terminal:
`setx DATABENTO_API_KEY "<your key>"`. This stores it in your user registry, not in code or logs.

## How it behaves
- Fetches `NQ.v.0` ohlcv-1m from GLBX.MDP3, from (last bar in CSV + 1 min) to today 00:00 UTC. It prints `get_cost` first and skips the download if the cost is over $1. History is never re-downloaded.
- Because `--end` is 00:00 UTC (19:00 ET the day before), the session that closed yesterday has its exit (today's 09:30 open) only after tonight's data arrives. Each trade is therefore logged **one run late**, and the run prints it as `pending` until then.
- Rows are keyed by (date, rule). Existing rows are never touched, and a second run on the same day appends nothing.
- `skipped:` rows cover roll overnights, holidays, early closes and gaps of more than 4 days.
- Exit = the first 09:30 open after the signal close, including early-close sessions such as the Labor Day morning. This differs from overnight_test.py on 1 of 80 days checked (2026-08 → 11). Every other day matched exactly.
- Editing or removing a live rule aborts the run (hash check). A new rule must be named in PREREG_FORWARD.md before its first run.

## Schedule daily (Windows Task Scheduler) — not executed
Task Scheduler uses **local** time. This PC is on *British Columbia Standard Time*:
10:30 ET = **08:30 local** in winter (Nov–Mar) and 07:30 local in summer. Schedule 08:30 local, which is 10:30 ET in winter and 11:30 ET in summer. Either time is fine, because the job only needs data up to 00:00 UTC.

```
schtasks /Create /TN "quant_lab_forward_test" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 08:30 /TR "cmd /c cd /d <project> && py forward_test.py >> logs\forward_run.log 2>&1"
```
Check it: `schtasks /Query /TN "quant_lab_forward_test" /V /FO LIST` · Run now: `schtasks /Run /TN "quant_lab_forward_test"` · Remove: `schtasks /Delete /TN "quant_lab_forward_test" /F`

The task runs only while you are logged in (the default). Weekday runs are enough. Friday's trade exits at Monday's open and is logged by the Tuesday run.

## Reminder
Both rules failed the backtest pass bar (ON_SMA200 OOS t = 1.72, beta). This rig measures how they perform live and is not a reason to trade them.
