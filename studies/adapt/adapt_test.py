"""Runs PREREG_ADAPT.md. Usage: py adapt_test.py [--holdout] [--nperm 500] [--jobs 14]
DEV only by default (hold-out data physically excluded). --holdout runs stage g once, only if a-f passed.
"""
import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np
import pandas as pd

import adapt_lib as L

SYSTEMS = ["ADAPTIVE", "FROZEN_EQUAL", "ADAPTIVE_NO_ML", "ML_ONLY", "BUY_HOLD"]


def load():
    return L.load_raw("data_adapt/NQ_1d.csv"), L.load_raw("data_adapt/ES_1d.csv")


def dev_sharpe_perm(args):
    seed, scale = args
    nq, es = load()
    pn, pe = L.permute_raw(nq, es, seed)
    r = L.run_pipeline(pn, pe, "NQ", scale=scale)
    return L.metrics(r["pnl"]["ADAPTIVE"], r["pos"]["ADAPTIVE"], L.DEV_START, L.DEV_END)["sharpe"]


def table(r, lo, hi, title):
    print(f"\n{title}")
    out = {}
    for k in SYSTEMS:
        m = L.metrics(r["pnl"][k], r["pos"][k], lo, hi)
        out[k] = m
        print(f"  {k:15s} net=${m['net']:>9,.0f}  ann=${m['ann']:>8,.0f}  vol=${m['vol']:>8,.0f}  "
              f"Sharpe={m['sharpe']:5.2f}  t={m['t']:5.2f}  maxDD=${m['maxdd']:>9,.0f}  "
              f"|expo|={m['expo']:.2f}  contracts/yr={m['tpy']:6.1f}")
    print("  net $ by year:")
    print(pd.DataFrame({k: v["years"] for k, v in out.items()}).round(0).to_string())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--holdout", action="store_true")
    ap.add_argument("--nperm", type=int, default=500)
    ap.add_argument("--jobs", type=int, default=14)
    ap.add_argument("--loss-scale", type=float, default=6.0, help="6 = v1 (PREREG_ADAPT), 2 = v2 (PREREG_ADAPT_V2)")
    a = ap.parse_args()
    sc = a.loss_scale
    print(f"Loss scale: {sc:g}  ({'v1 PREREG_ADAPT.md' if sc == 6 else 'v2 PREREG_ADAPT_V2.md' if sc == 2 else 'UNREGISTERED'})")
    nq_raw, es_raw = load()

    nq_d, es_d = L.align(nq_raw, es_raw, L.DEV_END)
    rn = L.prep(nq_d)["roll"].sum(); re_ = L.prep(es_d)["roll"].sum()
    print(f"Data (DEV-truncated): {len(nq_d)} aligned days {nq_d.index[0].date()} -> {nq_d.index[-1].date()}")
    print(f"Zeroed roll days: NQ {rn}, ES {re_}")
    print(f"No-lookahead assert: {L.lookahead_check(nq_raw, es_raw)} random days OK (features + rule experts); ML embargo asserted per retrain")

    r = L.run_pipeline(nq_raw, es_raw, "NQ", check=True, scale=sc)
    assert r["x"].index.max() <= L.DEV_END
    dev = table(r, L.DEV_START, L.DEV_END, f"DEV {L.DEV_START.date()} -> {L.DEV_END.date()} (NQ, $20/pt, $9.50/contract traded)")

    W = r["W"].loc[L.DEV_START:L.DEV_END]
    print("\nADAPTIVE weights (K=11): final / time-average / by year-end")
    yw = W.groupby(W.index.year).last().T
    yw.insert(0, "avg", W.mean()); yw.insert(0, "final", W.iloc[-1])
    print(yw.round(3).to_string())
    W10 = r["W10"].loc[L.DEV_START:L.DEV_END]
    print("\nADAPTIVE_NO_ML final weights:", W10.iloc[-1].round(3).to_dict())

    K = len(L.EXPERTS)
    A = dev["ADAPTIVE"]
    stages = []

    def stage(name, ok, detail):
        stages.append((name, ok, detail))
        print(f"\nSTAGE {name}: {'PASS' if ok else 'FAIL'} - {detail}")
        return ok

    yrs = A["years"]
    go = stage("a", A["sharpe"] > 0.6 and A["t"] > 2.5 and (yrs > 0).sum() >= 5,
               f"Sharpe {A['sharpe']:.2f} (>0.6), t {A['t']:.2f} (>2.5), positive years {(yrs > 0).sum()}/{len(yrs)} (>=5)")
    if go:
        go = stage("b", A["sharpe"] > dev["FROZEN_EQUAL"]["sharpe"],
                   f"ADAPTIVE {A['sharpe']:.2f} vs FROZEN_EQUAL {dev['FROZEN_EQUAL']['sharpe']:.2f}")
    coinw = W.iloc[-1][["COIN_A", "COIN_B", "COIN_C"]].mean()
    if go:
        go = stage("c", coinw <= 1.2 / K, f"mean final COIN weight {coinw:.3f} (<= {1.2 / K:.3f})")
    if go:
        B = dev["BUY_HOLD"]
        ok = A["sharpe"] > B["sharpe"] or abs(A["maxdd"]) < abs(B["maxdd"]) * A["expo"]
        go = stage("d", ok, f"Sharpe {A['sharpe']:.2f} vs BH {B['sharpe']:.2f}; |DD| {abs(A['maxdd']):,.0f} vs "
                            f"BH x expo {abs(B['maxdd']) * A['expo']:,.0f}")
    if go:
        t0 = time.time()
        with ProcessPoolExecutor(a.jobs) as ex:
            null = np.array(list(ex.map(dev_sharpe_perm, [(i, sc) for i in range(a.nperm)])))
        p = (null >= A["sharpe"]).mean()
        go = stage("e", p <= 0.05, f"{a.nperm} block-permutation nulls, null Sharpe mean {null.mean():.2f} "
                                   f"sd {null.std():.2f}, p = {p:.3f} (<=0.05) [{time.time() - t0:.0f}s]")
    if go:
        re = L.run_pipeline(nq_raw, es_raw, "ES", scale=sc)
        me = L.metrics(re["pnl"]["ADAPTIVE"], re["pos"]["ADAPTIVE"], L.DEV_START, L.DEV_END)
        go = stage("f", me["sharpe"] > 0.3 and np.sign(me["sharpe"]) == np.sign(A["sharpe"]),
                   f"ES ADAPTIVE DEV Sharpe {me['sharpe']:.2f}, net ${me['net']:,.0f}")
    if not go:
        print(f"\nVERDICT: stopped at stage {stages[-1][0]}. NO EDGE. Hold-out stays sealed.")
        return
    if not a.holdout:
        print("\nStages a-f passed. Run once with --holdout for stage g.")
        return
    rh = L.run_pipeline(nq_raw, es_raw, "NQ", end=None, scale=sc)
    hi = rh["x"].index.max()
    table(rh, L.HOLD_START, hi, f"HOLD-OUT {L.HOLD_START.date()} -> {hi.date()}")
    mh = L.metrics(rh["pnl"]["ADAPTIVE"], rh["pos"]["ADAPTIVE"], L.HOLD_START, hi)
    stage("g", mh["net"] > 0 and mh["sharpe"] > 0.4, f"net ${mh['net']:,.0f}, Sharpe {mh['sharpe']:.2f}")


if __name__ == "__main__":
    main()
