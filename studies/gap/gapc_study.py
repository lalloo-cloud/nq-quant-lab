"""PREREG_GAPCONT.md. Default: DEV gate. --holdout: one-time hold-out for DEV passers."""
import json
import os
import sys

import numpy as np
import pandas as pd

import gap_lib as g
import gapc_lib as c
import gapc_tests

CACHE = os.path.join(g.HERE, "gap_cache")
OUT = os.path.join(g.HERE, "results_gapcont.txt")
RES = os.path.join(CACHE, "gapc_dev.json")
MARK = os.path.join(CACHE, "gapc_holdout_done.flag")
LOG = os.path.join(g.HERE, "HOLDOUT_LOG.md")
lines = []


def say(s=""):
    print(s, flush=True)
    lines.append(str(s))


def stats(x):
    x = np.asarray(x, float)
    n = len(x)
    t = x.mean() / (x.std(ddof=1) / np.sqrt(n)) if n > 1 and x.std(ddof=1) > 0 else 0.0
    return n, x.sum(), (x.mean() if n else np.nan), t


def describe(T, v, span):
    s = pd.Series(T[f"{v}_net"].values, index=pd.DatetimeIndex(T["date"])).sort_index()
    n, net, avg, t = stats(s)
    eq = s.cumsum()
    w, l = s[s > 0].sum(), -s[s < 0].sum()
    m = dict(n=n, net=net, avg=avg, t=t, win=100 * (s > 0).mean(), pf=w / l if l > 0 else np.inf,
             sharpe=s.mean() / s.std(ddof=1) * np.sqrt(n / span) if n > 1 else 0.0,
             maxdd=(eq - eq.cummax()).min(), yr=s.groupby(s.index.year).sum(), s=s,
             long=T.loc[T["side"] > 0, f"{v}_net"], short=T.loc[T["side"] < 0, f"{v}_net"],
             how=T[f"{v}_how"].value_counts(normalize=True).round(2).to_dict())
    return m


def line(name, m):
    nl, sl, _, tl = stats(m["long"])
    ns, ss, _, ts = stats(m["short"])
    return (f"  {name:<20} n={m['n']:4d} net=${m['net']:>9,.0f} avg=${m['avg']:>7.1f} win={m['win']:5.1f}% "
            f"PF={m['pf']:4.2f} t={m['t']:5.2f} Sharpe={m['sharpe']:5.2f} maxDD=${m['maxdd']:>8,.0f} | "
            f"long n={nl} ${sl:,.0f} t={tl:.2f} | short n={ns} ${ss:,.0f} t={ts:.2f} | exits={m['how']}")


def events(inst, dev=True):
    E, _, _ = g.build_events(inst, sealed=True)
    E = E[E["small"] == 0]
    return E[E["date"] <= g.DEV_END] if dev else E[E["date"] > g.DEV_END]


def dev():
    gapc_tests.test_sim(); gapc_tests.test_cut60(); gapc_tests.test_cont_event()
    say("=== GAP CONTINUATION — DEV GATE 2015-01..2023-11 (PREREG_GAPCONT.md). Unit tests passed.")
    say("Note: hypothesis was generated on this DEV data; DEV is a gate, the sealed hold-out decides.")
    span = (g.DEV_END - pd.Timestamp("2015-01-01")).days / 365.25
    T = {inst: c.cont_trades(inst, events(inst)) for inst in ("NQ", "ES")}
    passed = []
    for typ in ("NWOG", "DWOG"):
        for v in c.VARIANTS:
            name = f"{typ}_{v}"
            mq = describe(T["NQ"][T["NQ"]["type"] == typ], v, span)
            me = describe(T["ES"][T["ES"]["type"] == typ], v, span)
            s = mq["s"]
            h1, h2 = s[s.index <= "2019-06-30"].sum(), s[s.index > "2019-06-30"].sum()
            ypos = int((mq["yr"] > 0).sum())
            chk = [("net>0", mq["net"] > 0), (f"t {mq['t']:.2f} > 2.73", mq["t"] > 2.73),
                   (f"H1 {h1:,.0f} > 0", h1 > 0), (f"H2 {h2:,.0f} > 0", h2 > 0),
                   (f"years>0 {ypos}/9 >= 5", ypos >= 5),
                   (f"long net {mq['long'].sum():,.0f} > 0", mq["long"].sum() > 0),
                   (f"short net {mq['short'].sum():,.0f} > 0", mq["short"].sum() > 0),
                   (f"ES net {me['net']:,.0f} > 0 & t {me['t']:.2f} > 2", me["net"] > 0 and me["t"] > 2)]
            ok = all(x for _, x in chk)
            say(f"\n{name}")
            say(line("NQ", mq))
            say("    by year: " + "  ".join(f"{y}:{x:,.0f}" for y, x in mq["yr"].items()))
            say(line("ES", me))
            say("    checks: " + "; ".join(f"[{'x' if x else ' '}] {k}" for k, x in chk) + f"  -> {'PASS' if ok else 'FAIL'}")
            if ok:
                passed.append(name)
    say(f"\nDEV PASSERS: {passed or 'none'}")
    if not passed:
        say("HOLD-OUT NOT OPENED. VERDICT: NO EDGE.")
    json.dump({"passed": passed}, open(RES, "w"))
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def holdout():
    if os.path.exists(MARK):
        sys.exit("gap-continuation hold-out already used; refusing.")
    passed = json.load(open(RES))["passed"]
    if not passed:
        sys.exit("no DEV passer; hold-out stays sealed.")
    open(MARK, "w").write("used")
    say("\n=== HOLD-OUT (D >= 2023-12-01), ONE RUN")
    T = {inst: c.cont_trades(inst, events(inst, dev=False), allow_holdout=True) for inst in ("NQ", "ES")}
    span = (T["NQ"]["date"].max() - pd.Timestamp("2023-12-01")).days / 365.25
    verdicts = []
    for name in passed:
        typ, v = name.split("_", 1)
        mq = describe(T["NQ"][T["NQ"]["type"] == typ], v, span)
        me = describe(T["ES"][T["ES"]["type"] == typ], v, span)
        ok = mq["net"] > 0 and mq["t"] > 2 and mq["long"].sum() > 0 and mq["short"].sum() > 0
        say(f"\n{name}")
        say(line("NQ hold-out", mq))
        say("    by year: " + "  ".join(f"{y}:{x:,.0f}" for y, x in mq["yr"].items()))
        say(line("ES hold-out (info)", me))
        say(f"    -> {'PASS' if ok else 'FAIL'}")
        verdicts.append(f"{name}: NQ n={mq['n']} net=${mq['net']:,.0f} t={mq['t']:.2f} -> {'PASS' if ok else 'FAIL'}")
    new = not os.path.exists(LOG)
    with open(LOG, "a", encoding="utf-8") as fh:
        if new:
            fh.write("# HOLDOUT_LOG — shared hold-out (2023-12-01..) uses. Each entry is a trial.\n\n")
        fh.write(f"- 2026-11-28 GAPCONT (PREREG_GAPCONT.md): {len(passed)} variant(s) tested once. " +
                 "; ".join(verdicts) + "\n")
    open(OUT, "a", encoding="utf-8").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    holdout() if "--holdout" in sys.argv else dev()
