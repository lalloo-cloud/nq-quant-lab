"""Broad search (PREREG_EMA_SEARCH.md). Usage: py ema_search.py rules|ml|holdout"""
import itertools
import os
import sys
import numpy as np
import pandas as pd
import ema_lib as E

NY = "America/New_York"
LINES = [20, 50, 100, 150, 200, 250]
TR_END = pd.Timestamp("2021-01-01", tz=NY)
DEV_END = E.DEV_END
OUT = "results_ema_search.txt"
FEAT9 = ["vol_ratio", "approach_speed", "dist20", "slope20", "vol_regime", "body_frac", "wick_toward", "tod", "consec"]
CONT = FEAT9[:7]
EVC = os.path.join(E.CACHE, "search_events.pkl")


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(s + "\n")


def prep_all():
    P = {}
    for s in ["NQ", "ES"]:
        d = E.load_bars(s)
        for tf in E.TFS:
            b = E.prep(d[tf], tf)
            for n in LINES:
                if f"L{n}" not in b:
                    b[f"L{n}"] = E.ema(b["close"].values, n)
            P[(s, tf)] = b
    return P


def get_events(P):
    if os.path.exists(EVC):
        return pd.read_pickle(EVC)
    rows = []
    for (s, tf), b in P.items():
        for n in LINES:
            e = E.events(b, n, None)
            e["label"] = None  # labels not used here
            e["sym"], e["tf"], e["N"] = s, tf, n
            rows.append(e)
    ev = pd.concat(rows, ignore_index=True)
    pd.to_pickle(ev, EVC)
    return ev


def windows(b, i):
    o, h, l, c = (b[x].values for x in ["open", "high", "low", "close"])
    n = len(o)
    idx = np.clip(i[:, None] + 1 + np.arange(E.H)[None, :], 0, n - 1)
    valid = (i[:, None] + 1 + np.arange(E.H)[None, :]) <= n - 1
    return o[idx], h[idx], l[idx], c[idx], valid


def sim_vec(W, side, line, atr, mode, k, m):
    O, Hh, Ll, C, valid = W
    s = side.astype(float)
    d = s if mode == "fade" else -s
    entry = O[:, 0]
    stop = line - d * m * atr
    tgt = entry + d * k * atr
    D = d[:, None]
    hi = np.where(D > 0, Hh, -Ll)
    lo = np.where(D > 0, Ll, -Hh)
    Op, Cp = D * O, D * C
    sp, tp, ep = d * stop, d * tgt, d * entry
    sh = (lo <= sp[:, None]) & valid
    th = (hi >= tp[:, None]) & valid
    BIG = E.H + 1
    fs = np.where(sh.any(1), sh.argmax(1), BIG)
    ft = np.where(th.any(1), th.argmax(1), BIG)
    last = np.where(valid, np.arange(E.H)[None, :], -1).max(1)
    ex = Cp[np.arange(len(d)), np.maximum(last, 0)]
    r = np.arange(len(d))
    stop_first = (fs <= ft) & (fs < BIG)
    ex = np.where(stop_first, np.minimum(sp, Op[r, np.minimum(fs, E.H - 1)]), ex)
    ex = np.where(~stop_first & (ft < BIG), tp, ex)
    return ex - ep  # points in trade direction


def bin_masks(g, cuts):
    """Return dict name -> bool array for single-feature bins."""
    out = {}
    for f in CONT:
        q1, q2 = cuts[f]
        x = g[f].values
        out[f"{f}=T1"] = x <= q1
        out[f"{f}=T2"] = (x > q1) & (x <= q2)
        out[f"{f}=T3"] = x > q2
    for j, nm in enumerate(E.TOD):
        out[f"tod={nm}"] = g["tod"].values == j
    cs = g["consec"].values
    out["consec=0-1"], out["consec=2-3"], out["consec=4+"] = cs <= 1, (cs >= 2) & (cs <= 3), cs >= 4
    return out


def all_filters(g, cuts):
    single = bin_masks(g, cuts)
    names = ["ALL"] + list(single)
    masks = [np.ones(len(g), bool)] + list(single.values())
    keys = list(single)
    for a, b_ in itertools.combinations(keys, 2):
        if a.split("=")[0] == b_.split("=")[0]:
            continue
        names.append(a + " & " + b_)
        masks.append(single[a] & single[b_])
    return names, np.array(masks)


def cuts_for(g):
    tr = g[g.time < TR_END]
    return {f: tuple(tr[f].quantile([1 / 3, 2 / 3]).values) for f in CONT}


def tstats(M, x):
    """M: (F, n) bool masks, x: (n,) values -> n, mean, t per filter."""
    Mf = M.astype(float)
    n = Mf.sum(1)
    s1 = Mf @ x
    s2 = Mf @ (x * x)
    mean = np.where(n > 0, s1 / np.maximum(n, 1), 0)
    var = np.where(n > 1, (s2 - n * mean ** 2) / np.maximum(n - 1, 1), np.nan)
    t = mean / np.sqrt(var / np.maximum(n, 1))
    return n, mean, np.nan_to_num(t)


def rules():
    if os.path.exists(OUT):
        os.remove(OUT)
    P = prep_all()
    ev = get_events(P)
    log("RULE SEARCH", "lines", LINES, "tfs", list(E.TFS), "modes fade/break, k 1/2/3, m 0.5/1/1.5")
    rows = []
    ntried = 0
    es_cache = {}
    for tf in E.TFS:
        for n in LINES:
            per = {}
            for s in ["NQ", "ES"]:
                g = ev[(ev.sym == s) & (ev.tf == tf) & (ev.N == n) & ev.dev].reset_index(drop=True)
                cuts = cuts_for(g)
                names, M = all_filters(g, cuts)
                W = windows(P[(s, tf)], g.i.values)
                per[s] = (g, names, M, W)
            for mode in ["fade", "break"]:
                for k in [1, 2, 3]:
                    for m in [0.5, 1, 1.5]:
                        res = {}
                        for s in ["NQ", "ES"]:
                            g, names, M, W = per[s]
                            net = sim_vec(W, g.side.values, g.line.values, g.atr.values, mode, k, m) * E.PV[s] - E.COST
                            tr = (g.time < TR_END).values
                            va = ~tr
                            res[s] = (tstats(M & tr, net), tstats(M & va, net), tstats(M, net))
                        (ntr, mtr, ttr), (nva, mva, tva), _ = res["NQ"]
                        _, _, (nes, mes, tes) = res["ES"]
                        ntried += len(names)
                        for j in np.where((ntr >= 100) & (mtr > 0) & (ttr > 3))[0]:
                            rows.append(dict(tf=tf, N=n, mode=mode, k=k, m=m, filt=names[j],
                                             n_tr=int(ntr[j]), avg_tr=mtr[j], t_tr=ttr[j],
                                             n_va=int(nva[j]), avg_va=mva[j], t_va=tva[j],
                                             n_es=int(nes[j]), avg_es=mes[j], t_es=tes[j]))
            log(f"  done {tf} EMA{n}: cumulative configs {ntried}, step1 survivors {len(rows)}")
    R = pd.DataFrame(rows)
    R.to_csv("ema_search_step1.csv", index=False)
    log(f"\nConfigs tried: {ntried}. Step 1 (TRAIN n>=100, t>3): {len(R)}  "
        f"(expected false positives at t>3 one-sided under null ~ {ntried * 0.00135:.0f} upper bound if all independent)")
    if len(R):
        s2 = R[(R.avg_va > 0) & (R.t_va > 2)]
        log(f"Step 2 (VAL t>2): {len(s2)}")
        s3 = s2[(s2.avg_es > 0) & (s2.t_es > 2)]
        log(f"Step 3 (ES DEV t>2): {len(s3)}")
        s3 = s3.sort_values("t_tr", ascending=False)
        s3.to_csv("ema_search_survivors.csv", index=False)
        log(R.sort_values("t_tr", ascending=False).head(25).to_string(index=False, float_format=lambda x: f"{x:.2f}"))
        if len(s3):
            log("\nSURVIVORS:\n" + s3.head(40).to_string(index=False, float_format=lambda x: f"{x:.2f}"))


def ml():
    from sklearn.ensemble import HistGradientBoostingClassifier
    P = prep_all()
    ev = get_events(P)
    log("\nML SEARCH (walk-forward, OOS 2018..2023-11)")
    rows = []
    for tf in E.TFS:
        for n in LINES:
            for mode in ["fade", "break"]:
                for k in [1, 2]:
                    out = {}
                    for s in ["NQ", "ES"]:
                        g = ev[(ev.sym == s) & (ev.tf == tf) & (ev.N == n) & ev.dev].reset_index(drop=True)
                        W = windows(P[(s, tf)], g.i.values)
                        net = sim_vec(W, g.side.values, g.line.values, g.atr.values, mode, k, 1.0) * E.PV[s] - E.COST
                        y = (net > 0).astype(int)
                        idx = P[(s, tf)].index
                        prob = np.full(len(g), np.nan)
                        for Y in range(2018, 2024):
                            y0 = pd.Timestamp(f"{Y}-01-01", tz=NY)
                            y1 = pd.Timestamp(f"{Y + 1}-01-01", tz=NY)
                            first = int(np.searchsorted(idx, y0))
                            trm = ((g.time < y0) & (g.i <= first - 1 - 24)).values
                            te = ((g.time >= y0) & (g.time < y1)).values
                            if te.sum() == 0:
                                continue
                            mdl = HistGradientBoostingClassifier(max_depth=3, max_leaf_nodes=8, learning_rate=0.05,
                                                                 max_iter=150, min_samples_leaf=50, l2_regularization=10.0,
                                                                 early_stopping=False, random_state=42,
                                                                 categorical_features=[f == "tod" for f in FEAT9])
                            mdl.fit(g.loc[trm, FEAT9].values, y[trm])
                            prob[te] = mdl.predict_proba(g.loc[te, FEAT9].values)[:, 1]
                        out[s] = (g, net, prob)
                    for thr in [0.55, 0.60]:
                        st = {}
                        for s in ["NQ", "ES"]:
                            g, net, prob = out[s]
                            sel = np.nan_to_num(prob) > thr
                            tr = sel & (g.time < TR_END).values
                            va = sel & (g.time >= TR_END).values
                            st[s] = [tstats(mm[None, :], net) for mm in (tr, va, sel)]
                        (a, b_, c_), (a2, b2, c2), _ = st["NQ"]
                        _, _, (a3, b3, c3) = st["ES"]
                        rows.append(dict(tf=tf, N=n, mode=mode, k=k, thr=thr, n_tr=int(a[0]), avg_tr=b_[0], t_tr=c_[0],
                                         n_va=int(a2[0]), avg_va=b2[0], t_va=c2[0], n_es=int(a3[0]), avg_es=b3[0], t_es=c3[0]))
            log(f"  done {tf} EMA{n}")
    R = pd.DataFrame(rows)
    R.to_csv("ema_search_ml.csv", index=False)
    log(f"ML configs: {len(R)}")
    log(R.sort_values("t_tr", ascending=False).head(20).to_string(index=False, float_format=lambda x: f"{x:.2f}"))
    s1 = R[(R.n_tr >= 100) & (R.avg_tr > 0) & (R.t_tr > 3)]
    s2 = s1[(s1.avg_va > 0) & (s1.t_va > 2)]
    s3 = s2[(s2.avg_es > 0) & (s2.t_es > 2)]
    log(f"ML step1 {len(s1)}  step2 {len(s2)}  step3 {len(s3)}")
    s3.to_csv("ema_search_ml_survivors.csv", index=False)


if __name__ == "__main__":
    {"rules": rules, "ml": ml}[sys.argv[1]]()
