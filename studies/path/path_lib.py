"""Opening-path day-type clustering (see PREREG_PATH.md)."""
import os
import pickle

import numpy as np
import pandas as pd

from harness import load_1m

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "path_cache")
DEV_START, DEV_END = pd.Timestamp("2018-01-01"), pd.Timestamp("2023-11-30")
H1_END = pd.Timestamp("2020-12-31")
COST = 19.0
PV = {"NQ": 20.0, "ES": 50.0}
K, NINIT, NPC, LEAN_SE = 4, 20, 3, 1.5


def load_days(inst):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, f"days_{inst}.pkl")
    if os.path.exists(p):
        with open(p, "rb") as fh:
            return pickle.load(fh)
    df = load_1m(os.path.join(HERE, "data", f"{inst}_1m.csv"))
    rth = df.between_time("09:30", "15:59")
    date = pd.to_datetime(rth.index.date)
    m = (rth.index.hour * 60 + rth.index.minute - 570).values
    t = pd.DataFrame({"date": date, "m": m, "o": rth["open"].values, "h": rth["high"].values,
                      "l": rth["low"].values, "c": rth["close"].values, "v": rth["volume"].values.astype(float),
                      "iid": rth["instrument_id"].values})
    t = t.drop_duplicates(["date", "m"]).sort_values(["date", "m"])
    all_dates = pd.DatetimeIndex(t["date"].unique())
    last = t[t["m"] == 389].set_index("date")
    cnt = t.groupby("date").size()
    comp = cnt[cnt == 390].index
    tc = t[t["date"].isin(comp)]
    n = len(comp)
    A = {k: tc[k].values.reshape(n, 390) for k in ("o", "h", "l", "c", "v", "iid")}
    # prior trading date (any RTH bar) close/iid at 15:59
    pos = all_dates.get_indexer(comp)
    prev = pd.DatetimeIndex([all_dates[i - 1] if i > 0 else pd.NaT for i in pos])
    prev_c = last["c"].reindex(prev).values
    prev_iid = last["iid"].reindex(prev).values
    one_iid = (A["iid"].min(1) == A["iid"].max(1))
    valid = one_iid & ~np.isnan(prev_c) & (prev_iid == A["iid"][:, 0])
    out = dict(dates=comp, A={k: v for k, v in A.items() if k != "iid"}, prev_c=prev_c, valid=valid)
    with open(p, "wb") as fh:
        pickle.dump(out, fh)
    return out


def features(days, W, decoy):
    A, dates = days["A"], days["dates"]
    O = A["o"][:, 0]
    lr_day = np.log(A["h"].max(1) / A["l"].min(1))
    AR = pd.Series(lr_day).shift(1).rolling(20, min_periods=20).mean().values
    wv = A["v"][:, :W].sum(1)
    wv_avg = pd.Series(wv).shift(1).rolling(20, min_periods=20).mean().values
    C = A["c"][:, :W]
    Cprev = np.column_stack([O, C[:, :-1]])
    r = np.log(C / Cprev)
    h = np.log(A["h"][:, :W] / Cprev)
    l = np.log(A["l"][:, :W] / Cprev)
    if decoy:
        for i, d in enumerate(dates):
            pm = np.random.default_rng(1000003 * W + d.toordinal()).permutation(W)
            r[i], h[i], l[i] = r[i, pm], h[i, pm], l[i, pm]
    P = np.cumsum(r, 1)
    P0 = np.column_stack([np.zeros(len(P)), P[:, :-1]])
    WH = (P0 + h).max(1)
    WL = (P0 + l).min(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        pts = P[:, 4::5] / AR[:, None]
        gap = np.log(O / days["prev_c"]) / AR
        evol = np.log(wv / wv_avg)
        shape = np.log((WH - WL) / np.maximum(np.abs(P[:, -1]), 0.1 * AR))
    X = np.column_stack([pts, gap, evol, shape])
    entry = A["o"][:, W]
    exit_ = A["c"][:, 389]
    ok = days["valid"] & np.isfinite(X).all(1) & np.isfinite(AR)
    return dict(dates=dates[ok], X=X[ok], y=np.log(exit_ / entry)[ok], pts=(exit_ - entry)[ok])


def kmeans(Z, k=K, n_init=NINIT, iters=300):
    best = None
    for s in range(n_init):
        rng = np.random.default_rng(s)
        c = [Z[rng.integers(len(Z))]]
        for _ in range(1, k):
            d2 = np.min(((Z[:, None, :] - np.array(c)[None]) ** 2).sum(2), 1)
            c.append(Z[rng.choice(len(Z), p=d2 / d2.sum())])
        c = np.array(c)
        for _ in range(iters):
            lab = ((Z[:, None, :] - c[None]) ** 2).sum(2).argmin(1)
            nc = np.array([Z[lab == j].mean(0) if (lab == j).any() else c[j] for j in range(k)])
            if np.allclose(nc, c):
                break
            c = nc
        lab = ((Z[:, None, :] - c[None]) ** 2).sum(2).argmin(1)
        inert = ((Z - c[lab]) ** 2).sum()
        if best is None or inert < best[0]:
            best = (inert, c, lab)
    return best[1], best[2]


def fit_assign(F, years):
    """Cluster fits for each refit year. Returns list of (year, train_idx, train_lab, test_idx, test_lab)."""
    out = []
    d = F["dates"]
    for Y in years:
        tr = np.where(d < pd.Timestamp(f"{Y}-01-01"))[0]
        te = np.where(d.year == Y)[0]
        if len(te) == 0:
            continue
        Xtr = F["X"][tr]
        mu, sd = Xtr.mean(0), Xtr.std(0)
        sd[sd == 0] = 1
        Ztr = (Xtr - mu) / sd
        _, _, Vt = np.linalg.svd(Ztr - Ztr.mean(0), full_matrices=False)
        V = Vt[:NPC].T
        cen_ = Ztr.mean(0)
        Ptr = (Ztr - cen_) @ V
        c, lab = kmeans(Ptr)
        Pte = (((F["X"][te] - mu) / sd) - cen_) @ V
        tl = ((Pte[:, None, :] - c[None]) ** 2).sum(2).argmin(1)
        out.append((Y, tr, lab, te, tl))
    return out


def leans(y, lab):
    res = []
    for j in range(K):
        v = y[lab == j]
        n = len(v)
        mu = v.mean() if n else 0.0
        se = v.std(ddof=1) / np.sqrt(n) if n > 1 else np.inf
        tj = mu / se if se > 0 else 0.0
        side = int(np.sign(mu)) if abs(tj) > LEAN_SE else 0
        res.append((n, mu, tj, side))
    return res


def sides(fits, y, ndays):
    s = np.zeros(ndays, int)
    info = []
    for Y, tr, lab, te, tl in fits:
        L = leans(y[tr], lab)
        s[te] = np.array([L[j][3] for j in tl])
        info.append((Y, L, np.bincount(tl, minlength=K)))
    return s, info


def pnl(side, pts, pv):
    return np.where(side != 0, side * pts * pv - COST, 0.0)


def metrics(dates, daily, side):
    tr = daily[side != 0]
    n = len(tr)
    eq = np.cumsum(daily)
    yr = pd.Series(daily, index=dates).groupby(dates.year).sum()
    if n < 2:
        return dict(n=n, net=tr.sum(), avg=np.nan, win=np.nan, pf=np.nan, t=0.0, sharpe=0.0,
                    maxdd=0.0, yr=yr)
    w, l = tr[tr > 0].sum(), -tr[tr < 0].sum()
    return dict(n=n, net=tr.sum(), avg=tr.mean(), win=100 * (tr > 0).mean(), pf=w / l if l > 0 else np.inf,
                t=tr.mean() / (tr.std(ddof=1) / np.sqrt(n)),
                sharpe=daily.mean() / daily.std() * np.sqrt(252) if daily.std() > 0 else 0.0,
                maxdd=(eq - np.maximum.accumulate(eq)).min(), yr=yr)


def fmt(name, m):
    return (f"{name:<16} n={m['n']:5d} net=${m['net']:>10,.0f} avg=${m['avg']:>7.1f} win={m['win']:5.1f}% "
            f"PF={m['pf']:5.2f} t={m['t']:6.2f} Sharpe={m['sharpe']:5.2f} maxDD=${m['maxdd']:>10,.0f}")
