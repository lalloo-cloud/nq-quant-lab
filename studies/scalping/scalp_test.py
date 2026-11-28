"""Scalping killer-test on 1-minute bars (NQ).

Question: does ANY simple 1-minute signal earn more than the cost of trading it?
Cost = $19 round trip per contract = 0.95 NQ points. If average GROSS points per
trade is below ~1.0, the idea is dead no matter how good it looks.

Rules are fixed in advance. 3 signals x 3 holding times = 9 variants:
  MOM5      : continue the last 5-minute move (sign of 5-min return)
  REV5      : fade the last 5-minute move
  VWAPFADE  : fade price when it is > 2 std-devs away from session VWAP
Hold N = 5, 15 or 30 minutes. One position at a time. Signal is read at the CLOSE
of bar t, entry at the OPEN of bar t+1 (no lookahead), exit at the CLOSE of bar t+N.
Only regular session (09:30-16:00 ET), never held overnight, minute gaps skipped.

With 9 variants, one will look good by luck: require |t| > 3 AFTER costs, and it
must hold in BOTH halves of the data.

Usage: py scalp_test.py data\\NQ_1m.csv
"""
import argparse

import numpy as np
import pandas as pd

from harness import load_1m

PV, COST = 20.0, 19.0


def prep(df):
    rth = df.between_time("09:30", "15:59")
    day_id = pd.factorize(rth.index.normalize())[0]
    g = rth.groupby(day_id)
    bar = g.cumcount().values
    tmin = ((rth.index - rth.index[0]) / pd.Timedelta("1min")).to_numpy()
    tp = (rth["high"] + rth["low"] + rth["close"]) / 3.0
    cum_pv = (tp * rth["volume"]).groupby(day_id).cumsum()
    cum_v = rth["volume"].groupby(day_id).cumsum().replace(0, np.nan)
    vwap = (cum_pv / cum_v).to_numpy()
    close = rth["close"].to_numpy()
    dev = close - vwap
    dev_sd = pd.Series(dev).rolling(60).std().to_numpy()
    r5 = np.full(len(close), np.nan)
    r5[5:] = close[5:] / close[:-5] - 1.0
    mom = np.where(bar >= 5, np.sign(r5), 0)
    mom = np.nan_to_num(mom).astype(int)
    z = np.where(bar >= 60, dev / dev_sd, np.nan)
    fade = np.where(z > 2, -1, np.where(z < -2, 1, 0)).astype(int)
    return dict(open=rth["open"].to_numpy(), close=close, day_id=day_id, tmin=tmin,
                dates=rth.index.normalize().tz_localize(None).to_numpy(),
                signals={"MOM5": mom, "REV5": -mom, "VWAPFADE": fade})


def run(P, pos, N):
    n = len(P["close"])
    idx = np.flatnonzero(pos != 0)
    idx = idx[idx + N < n]
    d, tm = P["day_id"], P["tmin"]
    ok = (d[idx + N] == d[idx]) & ((tm[idx + N] - tm[idx]) <= N + 1.5) & ((tm[idx + 1] - tm[idx]) <= 1.5)
    idx = idx[ok]
    sel, i = [], 0
    while i < len(idx):  # one position at a time
        sel.append(idx[i])
        i = np.searchsorted(idx, idx[i] + N + 1, side="left")
    sel = np.array(sel, dtype=int)
    if len(sel) == 0:
        return None
    gross = pos[sel] * (P["close"][sel + N] - P["open"][sel + 1])  # points
    return gross, P["dates"][sel]


def stat(gross):
    net = gross * PV - COST
    n = len(net)
    if n < 30:
        return None
    return dict(n=n, gross=gross.mean(), net=net.mean(), win=100 * (net > 0).mean(),
                t=net.mean() / (net.std() / np.sqrt(n)), tot=net.sum())


def line(tag, s):
    if s is None:
        return f"{tag:24s} too few trades"
    return (f"{tag:24s} n={s['n']:7d}  gross={s['gross']:6.2f}pt  net/trade=${s['net']:7.1f}  "
            f"win={s['win']:4.1f}%  t={s['t']:6.2f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    P = prep(load_1m(ap.parse_args().path))
    half = np.sort(np.unique(P["dates"]))[len(np.unique(P["dates"])) // 2]
    print(f"Break-even: gross must beat {COST / PV:.2f} points per trade. 9 variants -> need |t|>3 net of costs, "
          f"in BOTH halves.\nSplit date: {str(half)[:10]}\n")
    for name, pos in P["signals"].items():
        for N in (5, 15, 30):
            r = run(P, pos, N)
            if r is None:
                print(f"{name}-{N}m: no trades")
                continue
            gross, dts = r
            print(line(f"{name}-{N}m ALL", stat(gross)))
            print(line("   first half", stat(gross[dts < half])))
            print(line("   second half", stat(gross[dts >= half])))
        print()
