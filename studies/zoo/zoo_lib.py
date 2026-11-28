"""Feature zoo: sessions, targets, feature labels (see PREREG_ZOO.md)."""
import os
import pickle

import numpy as np
import pandas as pd

from harness import load_1m

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "zoo_cache")
IS_END = pd.Timestamp("2023-11-30")
COST = 19.0
PV = {"NQ": 20.0, "ES": 50.0}
TARGETS = ["ON", "ID", "CC1", "CC5"]
LAG = {"ON": 0, "ID": 0, "CC1": 0, "CC5": 4}
T3 = ["T1", "T2", "T3"]
BINS = {
    "DOW": ["Mon", "Tue", "Wed", "Thu", "Fri"],
    "TOM": ["IN", "OUT"],
    "WOM": ["1", "2", "3", "4", "5"],
    "OPEX": ["QOPEX", "MOPEX", "NONE"],
    "HOL": ["PRE", "POST", "NONE"],
    "MOY": [str(m) for m in range(1, 13)],
    "RET_SIGN": ["UP", "DOWN"],
    "RET_T": T3, "RANGE_T": T3, "GAP_T": T3, "RV20_T": T3,
    "D20_T": T3, "D50_T": T3, "D200_T": T3,
    "CLOSEPOS": ["LOW", "MID", "HIGH"],
    "SPREAD": ["POS", "NEG"],
    "VOLR_T": T3, "LASTHR_T": T3, "FIRSTHR_T": T3,
    "MOON": ["Q0", "Q1", "Q2", "Q3"],
    "DOM_PAR": ["ODD", "EVEN"], "DOY_PAR": ["ODD", "EVEN"],
    "DIGSUM": ["0", "1", "2"],
    "COIN": ["0", "1"],
}
DECOYS = {"MOON", "DOM_PAR", "DOY_PAR", "DIGSUM", "COIN"}
CALENDAR = {"DOW", "TOM", "WOM", "OPEX", "HOL", "MOY"} | DECOYS
SESSION_FEATS = [f for f in BINS if f not in CALENDAR and f != "GAP_T"]  # use session k
assert sum(len(v) for v in BINS.values()) == 80
BIN_LIST = [(f, b) for f, bs in BINS.items() for b in bs]


def sessions(df):
    rth = df.between_time("09:30", "15:59")
    d = pd.DataFrame({
        "date": pd.to_datetime(rth.index.date),
        "hm": rth.index.hour * 60 + rth.index.minute,
        "open": rth["open"].values, "high": rth["high"].values,
        "low": rth["low"].values, "close": rth["close"].values,
        "volume": rth["volume"].values, "iid": rth["instrument_id"].values,
    })
    g = d.groupby("date")
    s = pd.DataFrame({
        "hm0": g["hm"].first(), "hm1": g["hm"].last(),
        "open": g["open"].first(), "close": g["close"].last(),
        "high": g["high"].max(), "low": g["low"].min(),
        "vol": g["volume"].sum(), "iid_o": g["iid"].first(), "iid_c": g["iid"].last(),
    })
    lh = d[d["hm"] >= 15 * 60].groupby("date")["volume"].sum()
    fh = d[d["hm"] < 10 * 60 + 30].groupby("date")
    s["lasthr_vol"] = lh.reindex(s.index).fillna(0)
    s["fh_range"] = (fh["high"].max() - fh["low"].min()).reindex(s.index)
    trading_days = s.index[s.index.dayofweek < 5]
    s = s[(s["hm0"] == 9 * 60 + 30) & (s["hm1"] == 15 * 60 + 59) & (s.index.dayofweek < 5)]
    return s, trading_days


def tercile(x):
    lo = x.shift(1).rolling(252, min_periods=200).quantile(1 / 3)
    hi = x.shift(1).rolling(252, min_periods=200).quantile(2 / 3)
    out = pd.Series(np.where(x < lo, "T1", np.where(x < hi, "T2", "T3")), index=x.index, dtype=object)
    out[x.isna() | lo.isna() | hi.isna()] = None
    return out


def calendar_labels(dates, trading_days):
    td = pd.DatetimeIndex(sorted(trading_days))
    tdset = set(td)
    tdf = pd.DataFrame(index=td)
    ym = td.year * 100 + td.month
    tdf["pos"] = tdf.groupby(ym).cumcount()
    tdf["pos_end"] = tdf.groupby(ym).cumcount(ascending=False)
    # month still in progress at data end: its last trading day is not in the data
    last = td.max()
    if (last + pd.offsets.BDay(1)).month == last.month:
        tdf.loc[ym == ym[-1], "pos_end"] = 99
    out = pd.DataFrame(index=dates)
    out["DOW"] = [BINS["DOW"][d.dayofweek] for d in dates]
    pos = tdf["pos"].reindex(dates)
    pe = tdf["pos_end"].reindex(dates)
    out["TOM"] = np.where((pos < 3) | (pe == 0), "IN", "OUT")
    out["WOM"] = [str((d.day - 1) // 7 + 1) for d in dates]

    def opex(d):
        first = d.replace(day=1)
        third_fri = first + pd.Timedelta(days=(4 - first.dayofweek) % 7 + 14)
        same_week = (d - pd.Timedelta(days=d.dayofweek)) == (third_fri - pd.Timedelta(days=4))
        if not same_week:
            return "NONE"
        return "QOPEX" if d.month in (3, 6, 9, 12) else "MOPEX"
    out["OPEX"] = [opex(d) for d in dates]
    lo, hi = td.min(), td.max()

    def hol(d):
        nxt = d + pd.Timedelta(days=3 if d.dayofweek == 4 else 1)
        prv = d - pd.Timedelta(days=3 if d.dayofweek == 0 else 1)
        if nxt <= hi and nxt not in tdset:
            return "PRE"
        if prv >= lo and prv not in tdset:
            return "POST"
        return "NONE"
    out["HOL"] = [hol(d) for d in dates]
    out["MOY"] = [str(d.month) for d in dates]
    # decoys
    jd = dates.to_julian_date() + 0.5  # noon UTC of the date
    age = np.mod(jd - 2451550.1, 29.530588853)
    out["MOON"] = ["Q%d" % int(a / 29.530588853 * 4) for a in age]
    out["DOM_PAR"] = np.where(dates.day % 2 == 1, "ODD", "EVEN")
    out["DOY_PAR"] = np.where(dates.dayofyear % 2 == 1, "ODD", "EVEN")
    out["DIGSUM"] = [str(sum(int(c) for c in d.strftime("%Y%m%d")) % 3) for d in dates]
    alld = pd.date_range("2010-01-01", "2027-12-31", freq="D")
    coin = pd.Series(np.random.default_rng(20261128).integers(0, 2, len(alld)), index=alld)
    out["COIN"] = coin.reindex(dates).astype(int).astype(str).values
    return out


def session_feats(s):
    f = pd.DataFrame(index=s.index)
    roll = s["iid_c"] != s["iid_c"].shift(1)
    roll.iloc[0] = True
    r = (s["close"] / s["close"].shift(1) - 1).where(~roll)
    f["_r"] = r
    f["RET_SIGN"] = pd.Series(np.where(r > 0, "UP", "DOWN"), index=s.index, dtype=object).where(r.notna(), None)
    f["RET_T"] = tercile(r)
    f["RANGE_T"] = tercile((s["high"] - s["low"]) / s["close"])
    gap = (s["open"] / s["close"].shift(1) - 1).where(s["iid_o"] == s["iid_c"].shift(1))
    f["GAP_T"] = tercile(gap)
    lr = np.log(s["close"] / s["close"].shift(1)).where(~roll)
    rv = lr.dropna().rolling(20).std().reindex(s.index).ffill()
    f["RV20_T"] = tercile(rv)
    C = np.exp(lr.fillna(0).cumsum())
    for n in (20, 50, 200):
        f[f"D{n}_T"] = tercile(C / C.rolling(n).mean() - 1)
    rng = s["high"] - s["low"]
    cp = ((s["close"] - s["low"]) / rng).where(rng > 0)
    f["CLOSEPOS"] = pd.Series(np.where(cp < 1 / 3, "LOW", np.where(cp < 2 / 3, "MID", "HIGH")),
                              index=s.index, dtype=object).where(cp.notna(), None)
    f["VOLR_T"] = tercile(s["vol"] / s["vol"].shift(1).rolling(20).mean())
    f["LASTHR_T"] = tercile(s["lasthr_vol"] / s["vol"])
    f["FIRSTHR_T"] = tercile((s["fh_range"] / rng).where(rng > 0))
    f["_roll"] = roll
    return f


def targets(s, roll):
    t = pd.DataFrame(index=s.index)
    nxt_o, nxt_io = s["open"].shift(-1), s["iid_o"].shift(-1)
    t["ON"] = (nxt_o - s["close"]).where((s["iid_c"] == nxt_io) & ~roll)
    t["ID"] = (s["close"] - s["open"]).where((s["iid_o"] == s["iid_c"]) & ~roll)
    t["CC1"] = (s["close"].shift(-1) - s["close"]).where((s["iid_c"] == s["iid_c"].shift(-1)) & ~roll)
    same = pd.Series(True, index=s.index)
    for j in range(1, 6):
        same &= s["iid_c"] == s["iid_c"].shift(-j)
    t["CC5"] = (s["close"].shift(-5) - s["close"]).where(same & ~roll)
    return t  # points, long, gross


def build_all(force=False):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, "zoo_build.pkl")
    if os.path.exists(p) and not force:
        with open(p, "rb") as fh:
            return pickle.load(fh)
    raw = {}
    for inst in ("NQ", "ES"):
        df = load_1m(os.path.join(HERE, "data", f"{inst}_1m.csv"))
        raw[inst] = sessions(df)
        del df
    td_nq = raw["NQ"][1]
    out = {}
    sf = {k: session_feats(raw[k][0]) for k in raw}
    for inst in ("NQ", "ES"):
        s = raw[inst][0]
        f = sf[inst]
        oth = sf["ES"]["_r"].reindex(s.index)
        nq = sf["NQ"]["_r"].reindex(s.index)
        es = sf["ES"]["_r"].reindex(s.index)
        sp = es - nq
        f["SPREAD"] = pd.Series(np.where(sp > 0, "POS", "NEG"), index=s.index, dtype=object).where(sp.notna(), None)
        cal = calendar_labels(s.index, td_nq)
        tg = targets(s, f["_roll"])
        labels = {}
        for tgt in TARGETS:
            sess = f[SESSION_FEATS]
            if tgt == "ID":
                sess = sess.shift(1)  # session k = previous valid session
            lab = pd.concat([cal, sess, f[["GAP_T"]]], axis=1)[list(BINS)]
            labels[tgt] = lab
        out[inst] = {"targets": tg, "labels": labels, "sessions": s}
    with open(p, "wb") as fh:
        pickle.dump(out, fh)
    return out


def indicator(lab):
    """(D x 80) bool matrix in BIN_LIST order."""
    cols = [(lab[f].values == b) for f, b in BIN_LIST]
    return np.column_stack(cols)


def rule_stats(I, x, lag):
    """I: (D x R) bool, x: (D,) net $ with NaN = no valid trade. Returns n, mean, t, sum."""
    v = ~np.isnan(x)
    x0 = np.where(v, x, 0.0)
    Ie = I & v[:, None]
    n = Ie.sum(0).astype(float)
    s = Ie.T.astype(float) @ x0
    with np.errstate(invalid="ignore", divide="ignore"):
        mu = s / n
        e = Ie * (x0[:, None] - mu[None, :])
        g = (e * e).sum(0)
        for l in range(1, lag + 1):
            g = g + 2 * (1 - l / (lag + 1)) * (e[l:] * e[:-l]).sum(0)
        se2 = n / (n - 1) * g / n ** 2
        t = mu / np.sqrt(se2)
    t = np.where(n >= 2, t, 0.0)
    t = np.nan_to_num(t)
    return n, mu, t, s


def daily_metrics(dates, I_col, x):
    """For one rule: daily P&L incl. zeros, Sharpe, maxDD, net by year."""
    v = ~np.isnan(x) & I_col
    pnl = pd.Series(np.where(v, np.nan_to_num(x), 0.0), index=dates)
    sh = pnl.mean() / pnl.std() * np.sqrt(252) if pnl.std() > 0 else 0.0
    eq = pnl.cumsum()
    dd = (eq - eq.cummax()).min()
    yr = pnl.groupby(pnl.index.year).sum().round(0)
    return sh, dd, yr
