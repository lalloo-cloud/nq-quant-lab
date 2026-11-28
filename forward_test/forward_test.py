"""Paper-only overnight forward test. NO broker, NO orders. See PREREG_FORWARD.md.

Each run:
  1. Fetch NQ.v.0 1-min bars after the last timestamp in data\\NQ_1m.csv up to
     today 00:00 UTC (cost checked first, skip if > $1), append.
  2. Build RTH sessions (09:30-15:59 ET), evaluate rules.py for every signal
     day >= 2026-11-25 whose next 09:30 open is available.
  3. Append NEW (date, rule) rows to logs\\forward_trades.csv. Existing rows are
     never modified. Running twice changes nothing.

Usage: py forward_test.py [--dry-run] [--no-fetch]
API key: read by the databento client from env DATABENTO_API_KEY (never logged).
"""
import argparse
import hashlib
import inspect
import json
import os
import pathlib
import sys
import warnings

import numpy as np
import pandas as pd

from harness import load_1m
from rules import RULES

DATA = pathlib.Path("data/NQ_1m.csv")
LOGDIR = pathlib.Path("logs")
LOG = LOGDIR / "forward_trades.csv"
HASHES = LOGDIR / "rule_hashes.json"
LIVE_START = pd.Timestamp("2026-11-25")
PV, COST, MAX_COST = 20.0, 19.0, 1.00
COLS = ["date", "rule", "position", "entry", "exit", "gross_pts", "net_$", "cumulative_$", "status"]


# ---------------------------------------------------------------- data fetch
def last_timestamp(path):
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - 4096))
        lines = f.read().decode().strip().splitlines()
    return pd.Timestamp(lines[-1].split(",")[0])


def fetch(dry):
    if not os.environ.get("DATABENTO_API_KEY"):
        print("fetch: DATABENTO_API_KEY not set -> skipped (evaluating existing data)")
        return
    warnings.filterwarnings("ignore")
    import databento as db

    last = last_timestamp(DATA)
    start = last + pd.Timedelta(minutes=1)
    end = pd.Timestamp.now(tz="UTC").normalize()
    if start >= end:
        print(f"fetch: up to date (last bar {last})")
        return
    q = dict(dataset="GLBX.MDP3", schema="ohlcv-1m", stype_in="continuous",
             symbols=["NQ.v.0"], start=start.isoformat(), end=end.isoformat())
    client = db.Historical()
    cost = client.metadata.get_cost(**q)
    print(f"fetch: {start} -> {end}  est. cost ${cost:.4f}")
    if cost > MAX_COST:
        print(f"fetch: cost > ${MAX_COST:.2f} -> skipped")
        return
    if dry:
        print("fetch: dry-run, not downloading")
        return
    df = client.timeseries.get_range(**q).to_df()
    if len(df) == 0:
        print("fetch: 0 new bars")
        return
    header = pd.read_csv(DATA, nrows=0).columns.tolist()
    df = df.reset_index()
    df = df[pd.to_datetime(df["ts_event"], utc=True) > last][header]
    df.to_csv(DATA, mode="a", header=False, index=False)
    print(f"fetch: appended {len(df):,} bars ({df['ts_event'].iloc[0]} -> {df['ts_event'].iloc[-1]})")


# ---------------------------------------------------------------- rule guard
def check_rule_hashes(dry):
    cur = {k: hashlib.sha256(inspect.getsource(f).encode()).hexdigest() for k, f in RULES.items()}
    old = json.loads(HASHES.read_text()) if HASHES.exists() else {}
    changed = [k for k in old if k in cur and old[k] != cur[k]]
    removed = [k for k in old if k not in cur]
    if changed or removed:
        sys.exit(f"ABORT: live rule edited/removed: {changed + removed}. Rules are frozen once live.")
    new = [k for k in cur if k not in old]
    if new and not dry:
        prereg = pathlib.Path("PREREG_FORWARD.md").read_text(encoding="utf-8")
        missing = [k for k in new if k not in prereg]
        if missing:
            sys.exit(f"ABORT: rules not in PREREG_FORWARD.md: {missing}")
        old.update({k: cur[k] for k in new})
        HASHES.write_text(json.dumps(old, indent=2))
        print(f"rules registered as live: {new}")


# ---------------------------------------------------------------- sessions
def sessions(df):
    """Per calendar date with any RTH bar: open (09:30 bar), close (15:59 bar), ids."""
    rth = df.between_time("09:30", "15:59")
    rows = []
    for day, g in rth.groupby(rth.index.date):
        hm = g.index.strftime("%H:%M")
        rows.append({"date": pd.Timestamp(day),
                     "open": g["open"].iloc[0] if hm[0] == "09:30" else np.nan,
                     "close": g["close"].iloc[-1] if hm[-1] == "15:59" else np.nan,
                     "iid_o": g["instrument_id"].iloc[0], "iid_c": g["instrument_id"].iloc[-1],
                     "full": hm[0] == "09:30" and hm[-1] == "15:59"})
    return pd.DataFrame(rows).set_index("date")


def evaluate(s, last_bar_date, done):
    """Rows for signal days >= LIVE_START not yet logged. Returns (rows, pending)."""
    full = s[s["full"]]  # same filter as overnight_test.build -> SMA200 on same closes
    rows, pending = [], []
    days = pd.bdate_range(LIVE_START, last_bar_date)
    for d in days:
        todo = [r for r in RULES if (d.strftime("%Y-%m-%d"), r) not in done]
        if not todo:
            continue
        base = {"date": d.strftime("%Y-%m-%d")}
        if d not in full.index:
            why = "no RTH bars (holiday/missing)" if d not in s.index else "incomplete RTH session (early close/gap)"
            rows += [dict(base, rule=r, status=f"skipped: {why}") for r in todo]
            continue
        hist = full.loc[:d]
        later = s[(s.index > d) & s["open"].notna()]
        if later.empty:
            pending += [(base["date"], r, RULES[r](hist)) for r in todo]
            continue
        nxt = later.iloc[0]
        entry, iid = hist["close"].iloc[-1], hist["iid_c"].iloc[-1]
        if (nxt.name - d).days > 4:  # longer than a weekend/holiday -> data gap
            rows += [dict(base, rule=r, status=f"skipped: missing data before {nxt.name.date()} open")
                     for r in todo]
            continue
        for r in todo:
            pos = int(RULES[r](hist))
            if nxt["iid_o"] != iid:
                rows.append(dict(base, rule=r, position=pos, entry=entry,
                                 status="skipped: contract roll overnight"))
                continue
            pts = (nxt["open"] - entry) * pos
            rows.append(dict(base, rule=r, position=pos, entry=entry, exit=nxt["open"],
                             gross_pts=round(pts, 2), **{"net_$": round(pts * PV - COST * pos, 2)},
                             status="ok"))
    return rows, pending


def summary(log, s):
    print("\nFORWARD SUMMARY (paper, live since 2026-11-25)")
    ok = log[log["status"] == "ok"]
    for r in RULES:
        x = ok[ok["rule"] == r]["net_$"].astype(float)
        n = int((ok[ok["rule"] == r]["position"].astype(int) == 1).sum())
        if len(x) == 0:
            print(f"  {r:<10} n=0")
            continue
        eq = x.cumsum()
        sh = x.mean() / x.std(ddof=1) * np.sqrt(252) if len(x) > 1 and x.std(ddof=1) > 0 else float("nan")
        print(f"  {r:<10} sessions={len(x):3d} trades={n:3d}  net=${x.sum():>9,.0f}  "
              f"Sharpe={sh:5.2f}  maxDD=${(eq - eq.cummax()).min():>8,.0f}")
    # BUY_HOLD over same live window: intraday (same contract) + overnight, no costs
    dates = pd.to_datetime(ok["date"].unique())
    if len(dates):
        bh = []
        for d in sorted(dates):
            row = s.loc[d]
            intra = (row["close"] - row["open"]) if row["iid_o"] == row["iid_c"] and pd.notna(row["open"]) else 0.0
            on = ok[(ok["date"] == d.strftime("%Y-%m-%d"))]
            on_pts = float(on["exit"].iloc[0]) - float(on["entry"].iloc[0])
            bh.append((intra + on_pts) * PV)
        bh = pd.Series(bh)
        eq = bh.cumsum()
        sh = bh.mean() / bh.std(ddof=1) * np.sqrt(252) if len(bh) > 1 and bh.std(ddof=1) > 0 else float("nan")
        print(f"  {'BUY_HOLD':<10} sessions={len(bh):3d}  net=${bh.sum():>9,.0f}  "
              f"Sharpe={sh:5.2f}  maxDD=${(eq - eq.cummax()).min():>8,.0f}  (no costs, reference)")
    if len(dates) < 60:
        print(f"  NOTE: {len(dates)} live sessions; Sharpe/DD are noise until ~1 year of data.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="no download, no log writes")
    ap.add_argument("--no-fetch", action="store_true")
    a = ap.parse_args()
    LOGDIR.mkdir(exist_ok=True)

    check_rule_hashes(a.dry_run)
    if not a.no_fetch:
        fetch(a.dry_run)

    s = sessions(load_1m(DATA))
    last_bar_date = s.index.max()
    log = pd.read_csv(LOG, dtype={"date": str}) if LOG.exists() else pd.DataFrame(columns=COLS)
    done = set(zip(log["date"], log["rule"]))
    rows, pending = evaluate(s, last_bar_date, done)

    new = pd.DataFrame(rows, columns=COLS)
    if len(new):
        for r in RULES:  # cumulative continues from last logged value per rule
            prev = log[log["rule"] == r]["cumulative_$"].dropna()
            base = float(prev.iloc[-1]) if len(prev) else 0.0
            m = new["rule"] == r
            new.loc[m, "cumulative_$"] = (base + new.loc[m, "net_$"].fillna(0).cumsum()).round(2)
    print(f"\nlast session in data: {last_bar_date.date()}   new log rows: {len(new)}")
    if len(new):
        print(new.to_string(index=False))
    for d, r, p in pending:
        print(f"  pending: {d} {r} position={p} (exit at next 09:30 open, logged next run)")

    if len(new) and not a.dry_run:
        new.to_csv(LOG, mode="a", header=not LOG.exists(), index=False)
        print(f"appended {len(new)} rows -> {LOG}")
    elif a.dry_run:
        print("dry-run: nothing written")
    full_log = pd.concat([log, new]) if len(new) else log
    summary(full_log, s)


if __name__ == "__main__":
    main()
