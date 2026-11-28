"""NQ/ES daily relative value test. Rules fixed in PREREG.md (trials 6-8).

Usage: py relval_test.py [--nq data\\NQ_1m.csv] [--es data\\ES_1m.csv]
"""
import argparse

import numpy as np
import pandas as pd

from harness import load_1m

PV_NQ, PV_ES, COST = 20.0, 50.0, 19.0
WIN = 60


def closes(df, tag):
    rth = df.between_time("09:30", "15:59")
    rows = []
    for day, g in rth.groupby(rth.index.date):
        hm = g.index.strftime("%H:%M")
        if hm[0] != "09:30" or hm[-1] != "15:59":
            continue
        rows.append({"date": pd.Timestamp(day), f"{tag}": g["close"].iloc[-1],
                     f"{tag}_id": g["instrument_id"].iloc[-1]})
    return pd.DataFrame(rows).set_index("date")


def build(nq_path, es_path):
    d = closes(load_1m(nq_path), "nq").join(closes(load_1m(es_path), "es"), how="inner")
    d["roll"] = (d["nq_id"] != d["nq_id"].shift()) | (d["es_id"] != d["es_id"].shift())
    d.iloc[0, d.columns.get_loc("roll")] = True
    rn = np.log(d["nq"]).diff().where(~d["roll"], 0.0).fillna(0.0)
    re = np.log(d["es"]).diff().where(~d["roll"], 0.0).fillna(0.0)
    s = rn.cumsum() - re.cumsum()
    m, sd = s.rolling(WIN).mean(), s.rolling(WIN).std(ddof=1)
    d["z"] = (s - m) / sd
    d["nq_ret"] = (d["nq"] / d["nq"].shift() - 1.0).where(~d["roll"])
    return d


def simulate(d, thr, max_hold, exit0):
    nq, es, z = d["nq"].values, d["es"].values, d["z"].values
    roll = d["roll"].values
    n = len(d)
    mtm = np.zeros(n)
    trades = []
    pos = 0  # NQ sign: +1 long NQ/short ES, -1 short NQ/long ES
    N = held = t0 = 0
    last_exit = -1
    for t in range(n):
        if pos != 0:
            mtm[t] += pos * (nq[t] - nq[t - 1]) * PV_NQ - pos * N * (es[t] - es[t - 1]) * PV_ES
            held += 1
            next_roll = t + 1 < n and roll[t + 1]
            hit0 = exit0 and z[t] * (-pos) <= 0  # entry sign of z is -pos
            if held >= max_hold or hit0 or next_roll or t == n - 1:
                cost = COST * (1 + N)
                mtm[t] -= cost
                gross = pos * (nq[t] - nq[t0]) * PV_NQ - pos * N * (es[t] - es[t0]) * PV_ES
                trades.append({"entry": d.index[t0], "exit": d.index[t],
                               "net": gross - cost, "N": N, "side": pos, "held": held})
                pos, last_exit = 0, t
            continue
        if t == last_exit or roll[t] or np.isnan(z[t]) or t == n - 1:
            continue
        if t + 1 < n and roll[t + 1]:
            continue  # would be force-closed next close with zero holding; skip
        if abs(z[t]) > thr:
            pos = -1 if z[t] > 0 else 1
            N = max(1, int(round(nq[t] * PV_NQ / (es[t] * PV_ES))))
            held, t0 = 0, t
    return pd.Series(mtm, index=d.index), pd.DataFrame(trades)


def metrics(tr, mtm):
    n = len(tr)
    if n < 2:
        return dict(n=n)
    x = tr["net"]
    w, l = x[x > 0].sum(), -x[x < 0].sum()
    eq = mtm.cumsum()
    return dict(n=n, net=x.sum(), avg=x.mean(), win=100 * (x > 0).mean(),
                pf=w / l if l > 0 else float("inf"),
                t=x.mean() / (x.std(ddof=1) / np.sqrt(n)),
                sharpe=mtm.mean() / mtm.std(ddof=1) * np.sqrt(252) if mtm.std() > 0 else 0.0,
                maxdd=(eq - eq.cummax()).min())


def fmt(name, m):
    if m.get("n", 0) < 2:
        return f"  {name:11s} n={m.get('n', 0)} too few trades"
    return (f"  {name:11s} n={m['n']:4d}  net=${m['net']:>9,.0f}  avg/trade=${m['avg']:>7.1f}  "
            f"win={m['win']:4.1f}%  PF={m['pf']:4.2f}  t={m['t']:5.2f}  "
            f"Sharpe={m['sharpe']:5.2f}  maxDD=${m['maxdd']:>9,.0f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nq", default=r"data\NQ_1m.csv")
    ap.add_argument("--es", default=r"data\ES_1m.csv")
    a = ap.parse_args()
    d = build(a.nq, a.es)
    split = d.index[len(d) // 2]
    variants = {"RV_2": (2.0, 5, False), "RV_2_EXIT0": (2.0, 10, True), "RV_3": (3.0, 5, False)}
    res = {k: simulate(d, *v) for k, v in variants.items()}

    print(f"Aligned sessions: {len(d)}  {d.index[0].date()} -> {d.index[-1].date()}  "
          f"roll days: {int(d['roll'].sum())}")
    print(f"Variants: 3 (pre-registered, PREREG.md). Cost ${COST:.0f}/contract RT, "
          f"NQ ${PV_NQ:.0f}/pt, ES ${PV_ES:.0f}/pt. z window {WIN}d.")
    print(f"Split date: {split.date()}\n")
    halves = {}
    for title, lo, hi in (("ALL", None, None),
                          (f"IN-SAMPLE (< {split.date()})", None, split),
                          (f"OUT-OF-SAMPLE (>= {split.date()})", split, None)):
        print(title)
        for k, (mtm, tr) in res.items():
            tm = pd.Series(True, index=tr.index)
            dm = pd.Series(True, index=mtm.index)
            if lo is not None:
                tm &= tr["entry"] >= lo; dm &= mtm.index >= lo
            if hi is not None:
                tm &= tr["entry"] < hi; dm &= mtm.index < hi
            m = metrics(tr[tm], mtm[dm])
            halves.setdefault(k, {})[title.split()[0]] = m
            print(fmt(k, m))
        print()

    yr = pd.DataFrame({k: mtm.groupby(d.index.year).sum() for k, (mtm, _) in res.items()}).round(0)
    print("Net $ by year (daily MTM, costs at exit):")
    print(yr.to_string())

    print("\nCorrelation of daily P&L to NQ daily return (all days / in-position days only):")
    corr = {}
    for k, (mtm, tr) in res.items():
        ok = d["nq_ret"].notna()
        c_all = mtm[ok].corr(d["nq_ret"][ok])
        inpos = ok & (mtm != 0)
        c_in = mtm[inpos].corr(d["nq_ret"][inpos])
        corr[k] = c_all
        avgN = tr["N"].mean() if len(tr) else float("nan")
        print(f"  {k:11s} corr_all={c_all:+.3f}  corr_inpos={c_in:+.3f}  avg N(ES)={avgN:.2f}  "
              f"long-NQ trades={int((tr['side'] == 1).sum())} short-NQ trades={int((tr['side'] == -1).sum())}")

    print("\nPASS BAR: OOS t>3, net>0 both halves, >50% of years positive, |corr|<=0.30")
    for k in res:
        h = halves[k]
        oos, ins = h["OUT-OF-SAMPLE"], h["IN-SAMPLE"]
        active = yr[k][yr[k] != 0]
        c1 = oos.get("t", -9) > 3
        c2 = oos.get("net", -1) > 0 and ins.get("net", -1) > 0
        c3 = (active > 0).sum() > len(active) / 2
        c4 = abs(corr[k]) <= 0.30
        verdict = "PASS" if (c1 and c2 and c3 and c4) else "FAIL"
        print(f"  {k:11s} t>3:{c1}  both halves:{c2}  years {int((active > 0).sum())}/{len(active)}:{c3}  "
              f"beta:{c4}  -> {verdict}")


if __name__ == "__main__":
    main()
