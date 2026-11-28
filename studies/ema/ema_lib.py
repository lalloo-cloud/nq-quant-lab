"""EMA touch study library. See PREREG_EMA.md. No lookahead: asserted in check_no_lookahead()."""
import os
import numpy as np
import pandas as pd
from scipy.signal import lfilter
from harness import load_1m

LINES = [200, 150, 175, 225, 250]
TFS = {"5m": "5min", "15m": "15min", "60m": "60min"}
H = 24
COOLDOWN = 20
WARMUP = 400
DEV_END = pd.Timestamp("2023-12-01", tz="America/New_York")
COST = 19.0
PV = {"NQ": 20.0, "ES": 50.0}
CACHE = "ema_cache"
FEATS = ["vol_ratio", "approach_speed", "dist20", "slope20", "vol_regime",
         "body_frac", "wick_toward", "tod", "consec", "es_div"]
TOD = ["OPEN_HR", "MIDDAY", "CLOSE", "OVERNIGHT"]


def back_adjust(df):
    iid = df["instrument_id"].values
    roll = np.r_[False, iid[1:] != iid[:-1]]
    gap = np.zeros(len(df))
    o, c = df["open"].values, df["close"].values
    gap[roll] = o[roll] - c[np.r_[roll[1:], False]]
    cum = np.cumsum(gap)
    out = df[["open", "high", "low", "close", "volume"]].copy()
    for k in ["open", "high", "low", "close"]:
        out[k] = out[k].values - cum
    return out, int(roll.sum())


def resample(df, rule):
    r = df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    return r.dropna(subset=["open"])


def load_bars(sym):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, f"{sym}_bars.pkl")
    if os.path.exists(p):
        return pd.read_pickle(p)
    raw = load_1m(f"data/{sym}_1m.csv")
    adj, nroll = back_adjust(raw)
    d = {"rolls": nroll, "n1m": len(adj)}
    for tf, rule in TFS.items():
        d[tf] = resample(adj, rule)
    pd.to_pickle(d, p)
    return d


def ema(x, n):
    a = 2.0 / (n + 1)
    return lfilter([a], [1, -(1 - a)], x, zi=[(1 - a) * x[0]])[0]


def wilder_atr(h, l, c, n=14):
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    tr[0] = h[0] - l[0]
    a = 1.0 / n
    return lfilter([a], [1, -(1 - a)], tr, zi=[(1 - a) * tr[0]])[0]


def prep(bars, tf):
    """Add ATR, lines, rolling stats. All columns causal (value at i uses bars <= i)."""
    b = bars.copy()
    h, l, c = b["high"].values, b["low"].values, b["close"].values
    b["atr"] = wilder_atr(h, l, c)
    for n in LINES:
        b[f"L{n}"] = ema(c, n)
    b["vol_ma50_prev"] = b["volume"].shift(1).rolling(50).mean()
    b["atr_med250"] = b["atr"].rolling(250).median()
    step = pd.Timedelta(TFS[tf])
    ct = b.index + step
    m = ct.hour * 60 + ct.minute
    tod = np.full(len(b), 3)
    tod[(m > 570) & (m <= 630)] = 0
    tod[(m > 630) & (m <= 900)] = 1
    tod[(m > 900) & (m <= 960)] = 2
    b["tod"] = tod
    b["dirn"] = np.sign(b["close"] - b["open"])
    return b


def find_touches(b, n):
    L = b[f"L{n}"].values
    h, l = b["high"].values, b["low"].values
    cont = (l <= L) & (L <= h)
    above_prev = np.r_[False, l[:-1] > L[:-1]]
    below_prev = np.r_[False, h[:-1] < L[:-1]]
    recent = pd.Series(cont.astype(int)).shift(1).rolling(COOLDOWN, min_periods=COOLDOWN).max().values
    idx = np.arange(len(b))
    ok = cont & (above_prev | below_prev) & (recent == 0) & (idx >= WARMUP)
    t = np.where(ok)[0]
    s = np.where(above_prev[t], 1, -1)
    return t, s


def consec_toward(dirn, t, s, maxlook=50):
    out = np.zeros(len(t), dtype=int)
    for j, (ti, si) in enumerate(zip(t, s)):
        k = 0
        i = ti - 1
        want = -si
        while i >= 0 and k < maxlook and dirn[i] == want:
            k += 1
            i -= 1
        out[j] = k
    return out


def outcome(h, l, t, s, line, atr):
    up, dn = line + s * atr, line - s * atr
    end = min(t + H, len(h) - 1)
    hh, ll = h[t + 1:end + 1], l[t + 1:end + 1]
    if s == 1:
        bh, kh = hh >= up, ll <= dn
    else:
        bh, kh = ll <= up, hh >= dn
    for a, b_ in zip(bh, kh):
        if a and b_:
            return "AMBIGUOUS"
        if a:
            return "BOUNCE"
        if b_:
            return "BREAK"
    return "NONE"


def events(b, n, es_b=None):
    """Event table for line n on prepared bars b. es_b: prepared ES bars (same tf) for es_div."""
    t, s = find_touches(b, n)
    L = b[f"L{n}"].values
    o, h, l, c = (b[k].values for k in ["open", "high", "low", "close"])
    atr, v = b["atr"].values, b["volume"].values
    rng = h[t] - l[t]
    e = pd.DataFrame({"time": b.index[t], "i": t, "side": s, "line": L[t], "atr": atr[t]})
    e["vol_ratio"] = v[t] / b["vol_ma50_prev"].values[t]
    e["approach_speed"] = s * (c[t - 10] - c[t]) / atr[t]
    e["dist20"] = s * (c[t - 20] - L[t - 20]) / atr[t]
    e["slope20"] = s * (L[t] - L[t - 20]) / atr[t]
    e["vol_regime"] = atr[t] / b["atr_med250"].values[t]
    e["body_frac"] = np.where(rng > 0, np.abs(c[t] - o[t]) / np.where(rng > 0, rng, 1), 0.0)
    wick = np.where(s == 1, np.minimum(o[t], c[t]) - l[t], h[t] - np.maximum(o[t], c[t]))
    e["wick_toward"] = np.where(rng > 0, wick / np.where(rng > 0, rng, 1), 0.0)
    e["tod"] = b["tod"].values[t]
    e["consec"] = consec_toward(b["dirn"].values, t, s)
    if es_b is not None:
        nq_z = (c[t] - c[t - 10]) / atr[t]
        ec = es_b["close"].reindex(b.index)
        ea = es_b["atr"].reindex(b.index).values
        ec10 = ec.shift(10).values  # same-label alignment; shift on the NQ grid
        ecv = ec.values
        es_z = (ecv[t] - ec10[t]) / ea[t]
        e["es_div"] = -s * (nq_z - es_z)
    else:
        e["es_div"] = np.nan
    e["label"] = [outcome(h, l, ti, si, li, ai) for ti, si, li, ai in zip(t, s, L[t], atr[t])]
    e["dev"] = e["time"] < DEV_END
    return e


def simulate(b, e, k, mode="fade"):
    """Per-event trade net $ (points*pv added by caller). mode fade: d=s, stop=line-s*atr; break: d=-s, stop=line+s*atr."""
    o, h, l, c = (b[x].values for x in ["open", "high", "low", "close"])
    n = len(o)
    pts = np.full(len(e), np.nan)
    for j, (ti, si, li, ai) in enumerate(zip(e["i"].values, e["side"].values, e["line"].values, e["atr"].values)):
        if ti + 1 >= n:
            continue
        if mode == "fade":
            d, stop = si, li - si * ai
        else:
            d, stop = -si, li + si * ai
        entry = o[ti + 1]
        tgt = entry + d * k * ai
        end = min(ti + H, n - 1)
        ex = c[end]
        for i in range(ti + 1, end + 1):
            if d == 1:
                sh = l[i] <= stop
                th = h[i] >= tgt
                if sh:
                    ex = min(stop, o[i])
                    break
                if th:
                    ex = tgt
                    break
            else:
                sh = h[i] >= stop
                th = l[i] <= tgt
                if sh:
                    ex = max(stop, o[i])
                    break
                if th:
                    ex = tgt
                    break
        pts[j] = d * (ex - entry)
    return pts


def check_no_lookahead(b, n, tf, es_b=None, nsample=30, seed=1):
    """Truncation + perturbation tests: features/setup must not change when bars after t are
    removed/perturbed; outcome must not change when bars before t+1 (beyond setup) are perturbed."""
    full = events(b, n, es_b)
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(full), size=min(nsample, len(full)), replace=False)
    cols = ["side", "line", "atr"] + [f for f in FEATS if f != "es_div" or es_b is not None]
    for j in pick:
        row = full.iloc[j]
        t = int(row["i"])
        # truncation: recompute indicators on bars[:t+1] only
        bt = prep(b[["open", "high", "low", "close", "volume"]].iloc[:t + 1], tf)
        et_b = prep(es_b[["open", "high", "low", "close", "volume"]].loc[:bt.index[-1]], tf) if es_b is not None else None
        et = events(bt, n, et_b)
        r2 = et[et["i"] == t]
        assert len(r2) == 1, "touch at t not detected from truncated data"
        for col in cols:
            a, z = row[col], r2.iloc[0][col]
            assert (pd.isna(a) and pd.isna(z)) or np.isclose(a, z, rtol=1e-9, atol=1e-9), (col, a, z)
        # outcome only uses bars after t: perturb bars <= t-1 highs/lows far away -> label unchanged
        h, l = b["high"].values.copy(), b["low"].values.copy()
        h[:t] += 1e6
        l[:t] -= 1e6
        lab = outcome(h, l, t, int(row["side"]), row["line"], row["atr"])
        assert lab == row["label"], "outcome depends on bars before t+1"
        # and perturbing bars after t does change nothing in features (truncation covers it)
    return True
