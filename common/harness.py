"""Intraday momentum test harness (NQ or ES 1-minute bars).

Rules are FIXED IN ADVANCE (no parameter tuning), so there is little room to
overfit. Three variants only:

  BASE_LONG  : always long the last 30 min (RTH 15:30 -> 16:00 ET). The null.
               If momentum variants don't beat this, they are just drift.
  MOM        : Gao et al. (2018) rule. Sign of the return from yesterday's RTH
               close to 10:00 ET decides long/short for the last 30 minutes.
  MOM_VWAP   : same, but only trade when it agrees with price vs session VWAP
               at 15:30 (long needs price > VWAP, short needs price < VWAP).

Costs: $19 round trip per contract (matches the old bots: $10 slippage + $9
commission). NQ = $20/point.

Usage:  python harness.py data/NQ_1m.csv [--point-value 20] [--cost 19]
"""
import argparse

import numpy as np
import pandas as pd

TZ = "America/New_York"


def load_1m(path):
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df.index = df.index.tz_convert(TZ)
    return df.sort_index()


def build_days(df):
    """One row per RTH session with everything the strategies need.

    No lookahead: r1 uses only bars up to 09:59 close, VWAP only bars before
    15:30, entry is the 15:30 open, exit is the 15:59 close.
    """
    rth = df.between_time("09:30", "15:59").copy()
    rth["hm"] = rth.index.strftime("%H:%M")
    rows = []
    prev_close, prev_id = None, None
    for day, g in rth.groupby(rth.index.date):
        gi = g.set_index("hm")
        if "15:59" not in gi.index:
            prev_close, prev_id = None, None
            continue
        iid = gi["instrument_id"].iloc[-1] if "instrument_id" in gi else None
        close_now = gi.at["15:59", "close"]
        need = {"09:59", "15:30", "15:59"}
        same_contract = prev_id is None or iid is None or prev_id == iid
        if prev_close is not None and same_contract and need.issubset(gi.index):
            pre = g[g["hm"] < "15:30"]
            vol = pre["volume"].sum()
            if vol > 0:
                tp = (pre["high"] + pre["low"] + pre["close"]) / 3.0
                vwap = float((tp * pre["volume"]).sum() / vol)
                rows.append({
                    "date": pd.Timestamp(day),
                    "r1": gi.at["09:59", "close"] / prev_close - 1.0,
                    "entry": gi.at["15:30", "open"],
                    "exit": close_now,
                    "vwap": vwap,
                })
        prev_close, prev_id = close_now, iid
    return pd.DataFrame(rows).set_index("date")


def positions(days):
    sig = np.sign(days["r1"]).astype(int)
    vw = np.sign(days["entry"] - days["vwap"]).astype(int)
    return {
        "BASE_LONG": pd.Series(1, index=days.index),
        "MOM": sig,
        "MOM_VWAP": sig.where(sig == vw, 0),
    }


def pnl(days, pos, point_value, cost):
    gross = pos * (days["exit"] - days["entry"]) * point_value
    net = gross - np.where(pos != 0, cost, 0.0)
    return pd.Series(net, index=days.index)


def metrics(net, pos):
    """Stats on a per-day net P&L series ($ per 1 contract)."""
    traded = net[pos != 0]
    n = len(traded)
    if n < 2:
        return dict(n=n)
    w, l = traded[traded > 0].sum(), -traded[traded < 0].sum()
    eq = net.cumsum()
    daily_sd = net.std()
    return dict(
        n=n,
        net=net.sum(),
        avg=traded.mean(),
        win=100 * (traded > 0).mean(),
        pf=w / l if l > 0 else float("inf"),
        t=traded.mean() / (traded.std() / np.sqrt(n)),
        sharpe=(net.mean() / daily_sd * np.sqrt(252)) if daily_sd > 0 else 0.0,
        maxdd=(eq - eq.cummax()).min(),
    )


def fmt(name, m):
    if m.get("n", 0) < 2:
        return f"  {name:10s} too few trades"
    return (f"  {name:10s} n={m['n']:5d}  net=${m['net']:>10,.0f}  avg/trade=${m['avg']:>7.1f}  "
            f"win={m['win']:4.1f}%  PF={m['pf']:4.2f}  t={m['t']:5.2f}  "
            f"Sharpe={m['sharpe']:5.2f}  maxDD=${m['maxdd']:>9,.0f}")


def report(days, point_value, cost):
    pos = positions(days)
    half = days.index[len(days) // 2]
    print(f"Sessions: {len(days)}  {days.index.min().date()} -> {days.index.max().date()}")
    print(f"Variants tested: 3 (1 null + 2 rules). Costs: ${cost}/round trip, ${point_value}/pt.\n")
    for label, mask in [("ALL", slice(None)),
                        (f"IN-SAMPLE  (< {half.date()})", days.index < half),
                        (f"OUT-OF-SAMPLE (>= {half.date()})", days.index >= half)]:
        print(label)
        for k, p in pos.items():
            sub = days[mask]
            ps = p[mask]
            print(fmt(k, metrics(pnl(sub, ps, point_value, cost), ps)))
        print()
    print("Net $ by year (1 contract):")
    yearly = pd.DataFrame({k: pnl(days, p, point_value, cost).groupby(days.index.year).sum()
                           for k, p in pos.items()}).round(0)
    print(yearly.to_string())
    print("\nPass bar: OUT-OF-SAMPLE t > 2 after costs, positive in most years, and it must"
          "\nbeat BASE_LONG (otherwise it's just drift). Anything else = no edge.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--point-value", type=float, default=20.0)
    ap.add_argument("--cost", type=float, default=19.0)
    a = ap.parse_args()
    days = build_days(load_1m(a.path))
    report(days, a.point_value, a.cost)
