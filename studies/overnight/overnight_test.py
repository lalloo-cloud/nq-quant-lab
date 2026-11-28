"""Overnight-drift test (pre-registered, fixed rules, no tuning).

Why: intraday NQ showed zero gross edge (BASE_LONG intraday = -$66k net).
The index-futures literature says the equity premium accrues overnight
(RTH close -> next RTH open), not intraday. So: is overnight different?

Trade = ONE position per day: enter at 15:59 close, exit at next 09:30 open.
Decision uses only information known at the 15:59 close. Skips contract rolls.

Variants (5, fixed in advance):
  ID_LONG        reference: long intraday 09:30 open -> 15:59 close
  ON_LONG        null for overnight: long every night
  ON_AFTER_DOWN  long overnight only if today's RTH return (open->close) < 0
  ON_AFTER_UP    long overnight only if today's RTH return > 0
  ON_SMA200      long overnight only if close > SMA200 of daily RTH closes

PASS BAR (all must hold for a rule variant):
  - OUT-OF-SAMPLE t > 2 after costs (5 variants -> be suspicious of t<3)
  - net positive in BOTH halves
  - positive in most calendar years
  - HONESTY CHECK: this is long-biased in a bull market, so the real test is
    whether it beats BUY_HOLD (long all the time, ~no costs) on risk-adjusted
    terms (Sharpe, max drawdown). A rule that is just beta = no edge.

Usage: py overnight_test.py data\\NQ_1m.csv [--point-value 20] [--cost 19]
"""
import argparse

import numpy as np
import pandas as pd

from harness import load_1m


def build(df):
    rth = df.between_time("09:30", "15:59")
    rows = []
    for day, g in rth.groupby(rth.index.date):
        hm = g.index.strftime("%H:%M")
        if hm[0] != "09:30" or hm[-1] != "15:59":
            continue  # holiday / early close / gaps
        iid = g["instrument_id"].iloc[-1] if "instrument_id" in g else None
        iid0 = g["instrument_id"].iloc[0] if "instrument_id" in g else None
        rows.append({"date": pd.Timestamp(day), "open": g["open"].iloc[0],
                     "close": g["close"].iloc[-1], "iid_o": iid0, "iid_c": iid})
    d = pd.DataFrame(rows).set_index("date")
    d["next_open"] = d["open"].shift(-1)
    d["next_iid_o"] = d["iid_o"].shift(-1)
    d["rth_ret"] = d["close"] / d["open"] - 1.0
    d["sma200"] = d["close"].rolling(200).mean()
    # same contract across the whole overnight, else skip the night
    d["on_ok"] = d["next_open"].notna() & (d["iid_c"] == d["next_iid_o"])
    d["id_ok"] = d["iid_o"] == d["iid_c"]
    return d


def metrics(daily):
    x = daily.values
    n = len(x)
    if n < 30 or x.std(ddof=1) == 0:
        return "n/a"
    t = x.mean() / (x.std(ddof=1) / np.sqrt(n))
    sh = x.mean() / x.std(ddof=1) * np.sqrt(252)
    eq = daily.cumsum()
    dd = (eq - eq.cummax()).min()
    return (f"net=${x.sum():>10,.0f}  t={t:5.2f}  Sharpe={sh:5.2f}  "
            f"maxDD=${dd:>10,.0f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--point-value", type=float, default=20.0)
    ap.add_argument("--cost", type=float, default=19.0)
    a = ap.parse_args()
    pv, cost = a.point_value, a.cost

    d = build(load_1m(a.path))
    on_pts = d["next_open"] - d["close"]
    id_pts = d["close"] - d["open"]

    def run(pos, pts, ok):
        pos = pos.where(ok, 0)
        return pts.fillna(0) * pv * pos - cost * (pos != 0)

    one = pd.Series(1, index=d.index)
    res = {
        "ID_LONG": run(one, id_pts, d["id_ok"]),
        "ON_LONG": run(one, on_pts, d["on_ok"]),
        "ON_AFTER_DOWN": run((d["rth_ret"] < 0).astype(int), on_pts, d["on_ok"]),
        "ON_AFTER_UP": run((d["rth_ret"] > 0).astype(int), on_pts, d["on_ok"]),
        "ON_SMA200": run((d["close"] > d["sma200"]).astype(int), on_pts,
                         d["on_ok"] & d["sma200"].notna()),
    }
    # beta reference: long the whole time (intraday + overnight), no costs
    res["BUY_HOLD_ref"] = (id_pts.where(d["id_ok"], 0).fillna(0)
                           + on_pts.where(d["on_ok"], 0).fillna(0)) * pv

    split = d.index[len(d) // 2]
    print(f"Sessions: {len(d)}  {d.index[0].date()} -> {d.index[-1].date()}")
    print(f"Variants: 5 rules + buy&hold ref. Costs ${cost}/trade, ${pv}/pt.")
    print(f"Split date: {split.date()}\n")
    for title, sl in (("ALL", slice(None)),
                      (f"IN-SAMPLE (< {split.date()})", d.index < split),
                      (f"OUT-OF-SAMPLE (>= {split.date()})", d.index >= split)):
        print(title)
        for k, s in res.items():
            part = s[sl] if not isinstance(sl, slice) else s
            print(f"  {k:<14} {metrics(part)}")
        print()
    yr = pd.DataFrame(res).groupby(d.index.year).sum().round(0)
    print("Net $ by year (1 contract):")
    print(yr.to_string())
    print("\nExposure: ON_LONG trades",
          int((res['ON_LONG'] != 0).sum()), "nights;",
          "avg gross overnight move = "
          f"{on_pts[d['on_ok']].mean():.2f} pt vs {cost/pv:.2f} pt break-even;"
          f" avg intraday move = {id_pts[d['id_ok']].mean():.2f} pt")


if __name__ == "__main__":
    main()
