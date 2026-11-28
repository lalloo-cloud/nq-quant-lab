"""Experts, ML walk-forward, fixed-share Hedge aggregator, cost model. Rules: PREREG_ADAPT.md."""
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

DEV_START, DEV_END = pd.Timestamp("2014-01-01"), pd.Timestamp("2022-12-31")
HOLD_START = pd.Timestamp("2023-01-01")
COST_PER_CONTRACT = 9.50
THR, ALPHA, ML_HI, ML_LO = 0.33, 0.01, 0.55, 0.45
EXPERTS = ["ALWAYS_LONG", "CASH", "TREND_SMA200", "TSMOM_252", "TSMOM_21", "MEANREV_5",
           "VOL_TARGETED_LONG", "COIN_A", "COIN_B", "COIN_C", "ML_GBM"]
COIN_SEEDS = {"COIN_A": 101, "COIN_B": 202, "COIN_C": 303}
FEATS = ["r1", "r5", "r21", "r63", "vol20", "volratio", "dsma50", "dsma200", "rangepos", "gap", "es_nq5"]
GBM_PARAMS = dict(max_depth=2, max_iter=100, learning_rate=0.05, min_samples_leaf=100,
                  l2_regularization=1.0, early_stopping=False, random_state=0)


# ------------------------------------------------------------------ data
def load_raw(path):
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    df.index = df.index.tz_convert("UTC").tz_localize(None).normalize()
    df = df[df.index.dayofweek < 5]  # drop Sat/Sun UTC-day stub bars
    return df[["open", "high", "low", "close", "instrument_id"]].sort_index()


def align(nq, es, end=None):
    idx = nq.index.intersection(es.index)
    if end is not None:
        idx = idx[idx <= end]
    return nq.loc[idx].copy(), es.loc[idx].copy()


def prep(df):
    """Adds roll, lr, pts, adj, gap, rangepos. Uses only rows <= t for row t."""
    d = df.copy()
    d["roll"] = d["instrument_id"].ne(d["instrument_id"].shift()) & d["instrument_id"].shift().notna()
    lr = np.log(d["close"] / d["close"].shift())
    d["lr"] = lr.where(~d["roll"], 0.0).fillna(0.0)
    d["pts"] = (d["close"] - d["close"].shift()).where(~d["roll"], 0.0).fillna(0.0)
    d["adj"] = d["close"].iloc[0] * np.exp(d["lr"].cumsum())
    d["gap"] = (d["open"] / d["close"].shift() - 1.0).where(~d["roll"], 0.0).fillna(0.0)
    rng = d["high"] - d["low"]
    d["rangepos"] = ((d["close"] - d["low"]) / rng).where(rng > 0, 0.5)
    return d


def features(x, es, nq):
    """x = traded instrument (prepped); es/nq prepped for the cross feature."""
    P, lr = x["adj"], x["lr"]
    f = pd.DataFrame(index=x.index)
    for n in (1, 5, 21, 63):
        f[f"r{n}"] = np.log(P / P.shift(n))
    f["vol20"] = lr.rolling(20).std(ddof=1)
    f["volratio"] = f["vol20"] / lr.rolling(252).std(ddof=1)
    f["dsma50"] = 100 * (P / P.rolling(50).mean() - 1)
    f["dsma200"] = 100 * (P / P.rolling(200).mean() - 1)
    f["rangepos"] = x["rangepos"]
    f["gap"] = x["gap"]
    f["es_nq5"] = np.log(es["adj"] / es["adj"].shift(5)) - np.log(nq["adj"] / nq["adj"].shift(5))
    f["sma200"] = P.rolling(200).mean()
    f["vol20_med252"] = f["vol20"].rolling(252).median()
    return f


def coin(seed, n):
    return np.random.default_rng(seed).integers(0, 2, size=n) * 2 - 1


def rule_positions(x, f):
    P = x["adj"]
    sgn = lambda s: np.sign(s).fillna(0)
    e = pd.DataFrame(index=x.index)
    e["ALWAYS_LONG"] = 1.0
    e["CASH"] = 0.0
    e["TREND_SMA200"] = (P > f["sma200"]).astype(float).where(f["sma200"].notna(), 0.0)
    e["TSMOM_252"] = sgn(P / P.shift(252) - 1)
    e["TSMOM_21"] = sgn(P / P.shift(21) - 1)
    e["MEANREV_5"] = -sgn(P / P.shift(5) - 1)
    e["VOL_TARGETED_LONG"] = (f["vol20"] < f["vol20_med252"]).astype(float).where(f["vol20_med252"].notna(), 0.0)
    for k, s in COIN_SEEDS.items():
        e[k] = coin(s, len(x)).astype(float)
    return e


# ------------------------------------------------------------------ ML walk-forward
def ml_positions(x, f, start=DEV_START, check=False):
    from sklearn.ensemble import HistGradientBoostingClassifier

    n = len(x)
    X = f[FEATS].values
    nxt_lr = x["lr"].shift(-1).values
    nxt_roll = x["roll"].shift(-1, fill_value=True).values.astype(bool)
    valid = ~np.isnan(X).any(axis=1)
    label = (nxt_lr > 0).astype(int)
    pos = np.zeros(n)
    months = x.index.to_period("M")
    firsts = [i for i in range(n) if x.index[i] >= start and (i == 0 or months[i] != months[i - 1])]
    for k, m in enumerate(firsts):
        stop = firsts[k + 1] if k + 1 < len(firsts) else n
        j = np.arange(0, max(0, m - 5))  # j <= m-6  -> label day j+1 <= m-5
        j = j[valid[j] & ~nxt_roll[j]]
        if check:
            assert j.max() + 1 <= m - 5, "embargo violated"
        if len(j) < 200:
            continue
        clf = HistGradientBoostingClassifier(**GBM_PARAMS).fit(X[j], label[j])
        rows = np.arange(m, stop)
        rows = rows[valid[rows]]
        if len(rows):
            p = clf.predict_proba(X[rows])[:, 1]
            pos[rows] = np.where(p > ML_HI, 1.0, np.where(p < ML_LO, -1.0, 0.0))
    return pd.Series(pos, index=x.index, name="ML_GBM")


# ------------------------------------------------------------------ costs / P&L
def net_pts(pos, x, pv):
    """pos decided at close t -> P&L on t+1, net of costs (points). Array in, array out."""
    pos = np.asarray(pos, float)
    prev = np.concatenate([[0.0], pos[:-1]])
    pts, roll = x["pts"].values, x["roll"].values.astype(bool)
    out = np.zeros(len(pos))
    c = COST_PER_CONTRACT / pv
    out[1:] = pos[:-1] * pts[1:] - c * np.abs(pos[:-1] - prev[:-1]) - 2 * c * (pos[:-1] != 0) * roll[1:]
    return out


def hedge(E, R, s, start_i, K_names, scale=6.0):
    """E: positions (n,K), R: net pts (n,K), s: scale (n,). Returns positions, weight history."""
    n, K = E.shape
    w = np.full(K, 1.0 / K)
    pos = np.zeros(n)
    W = np.full((n, K), np.nan)
    t = 1
    for d in range(start_i, n):
        if d > start_i:
            loss = np.clip(0.5 - R[d] / (scale * s[d]), 0, 1) if s[d] > 0 else np.full(K, 0.5)
            w = w * np.exp(-np.sqrt(8 * np.log(K) / t) * loss)
            w /= w.sum()
            w = (1 - ALPHA) * w + ALPHA / K
            t += 1
        W[d] = w
        sc = float(w @ E[d])
        pos[d] = 1.0 if sc > THR else (-1.0 if sc < -THR else 0.0)
    return pos, pd.DataFrame(W, columns=K_names)


def frozen(E):
    sc = E.mean(axis=1)
    return np.where(sc > THR, 1.0, np.where(sc < -THR, -1.0, 0.0))


# ------------------------------------------------------------------ pipeline
def run_pipeline(nq_raw, es_raw, traded="NQ", end=DEV_END, check=False, scale=6.0):
    nq_r, es_r = align(nq_raw, es_raw, end)
    nq, es = prep(nq_r), prep(es_r)
    x, pv = (nq, 20.0) if traded == "NQ" else (es, 50.0)
    f = features(x, es, nq)
    E = rule_positions(x, f)
    E["ML_GBM"] = ml_positions(x, f, check=check)
    E = E[EXPERTS]
    R = np.column_stack([net_pts(E[c].values, x, pv) for c in EXPERTS])
    s = x["pts"].rolling(60).std(ddof=1).values
    i0 = int(np.searchsorted(x.index.values, np.datetime64(DEV_START)))
    Ev = E.values
    pos = {}
    pos["ADAPTIVE"], W = hedge(Ev, R, s, i0, EXPERTS, scale)
    k10 = [c for c in EXPERTS if c != "ML_GBM"]
    pos["ADAPTIVE_NO_ML"], W10 = hedge(E[k10].values, R[:, :10], s, i0, k10, scale)
    fe = frozen(Ev); fe[:i0] = 0
    pos["FROZEN_EQUAL"] = fe
    ml = E["ML_GBM"].values.copy(); ml[:i0] = 0
    pos["ML_ONLY"] = ml
    pnl = {k: pd.Series(net_pts(v, x, pv) * pv, index=x.index) for k, v in pos.items()}
    bh = pd.Series(x["pts"].values * pv, index=x.index)
    bh[x.index <= x.index[i0]] = 0.0
    bh.iloc[i0 + 1] -= COST_PER_CONTRACT
    pnl["BUY_HOLD"] = bh
    pos["BUY_HOLD"] = np.where(np.arange(len(x)) >= i0, 1.0, 0.0)
    W.index = W10.index = x.index
    return dict(x=x, f=f, E=E, pnl=pnl, pos={k: pd.Series(v, index=x.index) for k, v in pos.items()},
                W=W, W10=W10, nq=nq, es=es)


def lookahead_check(nq_raw, es_raw, n_samples=25, seed=7):
    """Features / rule positions at t must be identical when data after t is removed."""
    nq_r, es_r = align(nq_raw, es_raw, DEV_END)
    nq, es = prep(nq_r), prep(es_r)
    f = features(nq, es, nq)
    E = rule_positions(nq, f)
    rng = np.random.default_rng(seed)
    for t in sorted(rng.choice(np.arange(300, len(nq)), n_samples, replace=False)):
        nq_t, es_t = prep(nq_r.iloc[:t + 1]), prep(es_r.iloc[:t + 1])
        ft = features(nq_t, es_t, nq_t)
        Et = rule_positions(nq_t, ft)
        a, b = ft.iloc[-1].values, f.iloc[t].values
        assert np.allclose(a, b, equal_nan=True), f"feature lookahead at {nq.index[t]}"
        assert np.array_equal(Et.iloc[-1].values, E.iloc[t].values), f"expert lookahead at {nq.index[t]}"
    return n_samples


# ------------------------------------------------------------------ metrics
def metrics(pnl, pos, lo, hi):
    m = (pnl.index >= lo) & (pnl.index <= hi)
    x, p = pnl[m], pos[m]
    yrs = len(x) / 252
    eq = x.cumsum()
    sd = x.std(ddof=1)
    return dict(net=x.sum(), ann=x.mean() * 252, vol=sd * np.sqrt(252),
                sharpe=x.mean() / sd * np.sqrt(252) if sd > 0 else 0.0,
                t=x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else 0.0,
                maxdd=(eq - eq.cummax()).min(), expo=p.abs().mean(),
                tpy=p.diff().abs().fillna(p.abs()).sum() / yrs,
                years=x.groupby(x.index.year).sum())


# ------------------------------------------------------------------ permutation
def permute_raw(nq_raw, es_raw, seed, block=20):
    """Block-permute daily bar shapes (NQ & ES jointly) up to DEV_END; rebuild prices."""
    nq_r, es_r = align(nq_raw, es_raw, DEV_END)
    n = len(nq_r)
    starts = np.arange(1, n, block)
    order = np.random.default_rng(seed).permutation(len(starts))
    idx = np.concatenate([np.arange(starts[k], min(starts[k] + block, n)) for k in order])
    idx = np.concatenate([[0], idx])
    out = []
    for r in (nq_r, es_r):
        roll = (r["instrument_id"].ne(r["instrument_id"].shift()) & r["instrument_id"].shift().notna()).values
        lrc = np.log(r["close"] / r["close"].shift()).values
        lrc = np.where(roll, 0.0, np.nan_to_num(lrc))
        lo_, lh, ll = (np.log(r[c] / r["close"]).values for c in ("open", "high", "low"))
        lrc, lo_, lh, ll, roll = lrc[idx], lo_[idx], lh[idx], ll[idx], roll[idx]
        lrc[0] = 0.0
        c = r["close"].iloc[0] * np.exp(np.cumsum(lrc))
        iid = np.cumsum(roll.astype(int)) + 1
        out.append(pd.DataFrame({"open": c * np.exp(lo_), "high": c * np.exp(lh), "low": c * np.exp(ll),
                                 "close": c, "instrument_id": iid}, index=r.index))
    return out
