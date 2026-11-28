"""CME opening gaps (NWOG/DWOG) — see PREREG_GAP.md."""
import os
import pickle

import numpy as np
import pandas as pd

from harness import load_1m

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "gap_cache")
TZ = "America/New_York"
DEV_END = pd.Timestamp("2023-11-30")
COST = 19.0
PV = {"NQ": 20.0, "ES": 50.0}
MIN_G = {("NQ", "NWOG"): 15.0, ("NQ", "DWOG"): 8.0, ("ES", "NWOG"): 6.0, ("ES", "DWOG"): 3.25}
MIN = np.int64(60_000_000_000)  # ns per minute


def load_bars(inst):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, f"bars_{inst}.pkl")
    if os.path.exists(p):
        with open(p, "rb") as fh:
            return pickle.load(fh)
    df = load_1m(os.path.join(HERE, "data", f"{inst}_1m.csv"))
    df = df[~df.index.duplicated()]
    loc = df.index.tz_localize(None).as_unit("ns")
    b = dict(utc=df.index.tz_convert("UTC").tz_localize(None).as_unit("ns").values.astype("int64"),
             loc=loc.values.astype("int64"),
             o=df["open"].values, h=df["high"].values, l=df["low"].values, c=df["close"].values,
             v=df["volume"].values.astype(float), iid=df["instrument_id"].values,
             sess=(loc + pd.Timedelta(hours=6)).normalize().values,
             rth=((loc.hour * 60 + loc.minute >= 570) & (loc.hour * 60 + loc.minute < 960)))
    with open(p, "wb") as fh:
        pickle.dump(b, fh)
    return b


def utc_ns(day, hh, mm):
    return pd.Timestamp(day).replace(hour=hh, minute=mm).tz_localize(TZ).tz_convert("UTC").tz_localize(None).value


def loc_ns(day, hh, mm):
    return pd.Timestamp(day).replace(hour=hh, minute=mm).value


def sessions(b):
    s = pd.DataFrame({"sess": b["sess"], "h": b["h"], "l": b["l"], "c": b["c"], "iid": b["iid"],
                      "i": np.arange(len(b["c"]))})
    g = s.groupby("sess")
    S = pd.DataFrame({"H": g["h"].max(), "L": g["l"].min(), "C": g["c"].last(), "iid": g["iid"].last(),
                      "last_i": g["i"].last()})
    S = S[S.index.dayofweek < 5]
    same = S["iid"] == S["iid"].shift(1)
    Cp = S["C"].shift(1)
    tr = np.maximum(S["H"] - S["L"], np.maximum((S["H"] - Cp).abs(), (S["L"] - Cp).abs()))
    S["TR"] = np.where(same, tr, S["H"] - S["L"])
    S["ATR"] = S["TR"].rolling(14).mean()
    S["ATR_prev"] = S["ATR"].shift(1)
    S["ret1"] = (S["C"] / S["C"].shift(1) - 1).where(same)
    same5 = S["iid"] == S["iid"].shift(5)
    S["ret5"] = (S["C"] / S["C"].shift(5) - 1).where(same5)
    S["wkH"] = S["H"].rolling(5).max()
    S["wkL"] = S["L"].rolling(5).min()
    return S


def holidays(b):
    loc = pd.DatetimeIndex(b["loc"])
    rth_days = set(loc[b["rth"]].normalize())
    alld = pd.date_range(loc.min().normalize(), loc.max().normalize(), freq="B")
    return {d for d in alld if d not in rth_days}


def touch_idx(b, lo, hi, side_up, level):
    """first index in [lo,hi) touching level; side_up=True means need high>=level."""
    seg = b["h"][lo:hi] >= level if side_up else b["l"][lo:hi] <= level
    k = np.flatnonzero(seg)
    return lo + k[0] if len(k) else -1


def sim(b, side, ei, end, stop, target):
    """side +1 long/-1 short, enter at open of bar ei, exit by stop/target/time (close of end-1). pts."""
    entry = b["o"][ei]
    for i in range(ei, end):
        o, h, l = b["o"][i], b["h"][i], b["l"][i]
        if side < 0:
            if o >= stop: return -(o - entry), "stop", i
            if o <= target: return -(o - entry), "target", i
            if h >= stop: return -(stop - entry), "stop", i
            if l <= target: return -(target - entry), "target", i
        else:
            if o <= stop: return o - entry, "stop", i
            if o >= target: return o - entry, "target", i
            if l <= stop: return stop - entry, "stop", i
            if h >= target: return target - entry, "target", i
    return side * (b["c"][end - 1] - entry), "time", end - 1


def ext_trade(b, post, end, open_, G, level):
    """EXTENSION mechanics toward `level` (L or M). Returns (pts, how, trigger_i, entry_i) or None."""
    toward = np.sign(level - open_)  # +1 if level above open
    half = 0.5 * abs(G)
    if toward < 0:   # level below -> away = up
        k = np.flatnonzero(b["h"][post:end] >= open_ + half)
    else:
        k = np.flatnonzero(b["l"][post:end] <= open_ - half)
    if not len(k):
        return None
    trig = post + k[0]
    ei = trig + 1
    if ei >= end:
        return None
    assert trig < ei  # signal uses only bars before the entry bar
    entry = b["o"][ei]
    if (toward < 0 and entry <= level) or (toward > 0 and entry >= level):
        return None
    side = int(toward)
    stop = entry - side * half
    pts, how, _ = sim(b, side, ei, end, stop, level)
    return pts, how, trig, ei


def build_events(inst, sealed=True):
    b = load_bars(inst)
    S = sessions(b)
    hol = holidays(b)
    utc = b["utc"]
    loc = b["loc"]
    days = pd.date_range(pd.Timestamp(loc[0]).normalize(), pd.Timestamp(loc[-1]).normalize(), freq="B")
    rows, skips = [], {"NWOG": {}, "DWOG": {}}
    vol30_hist = {"NWOG": [], "DWOG": []}

    def skip(t, why):
        skips[t][why] = skips[t].get(why, 0) + 1

    for D in days:
        typ = "NWOG" if D.dayofweek == 4 else "DWOG"
        post_day = D + pd.Timedelta(days=2 if typ == "NWOG" else 0)
        morn = D + pd.Timedelta(days=3 if typ == "NWOG" else 1)
        pre = np.searchsorted(utc, utc_ns(D, 17, 0)) - 1
        if pre < 0 or pre + 1 >= len(utc):
            continue
        post = pre + 1
        if loc[pre] != loc_ns(D, 16, 59) or loc[post] != loc_ns(post_day, 18, 0):
            skip(typ, "timing"); continue
        end = np.searchsorted(utc, utc_ns(morn, 9, 30))
        if end - post < 60:
            skip(typ, "empty"); continue
        if not (b["iid"][pre:end] == b["iid"][pre]).all():
            skip(typ, "roll"); continue
        L = b["c"][pre]
        op = b["o"][post]
        G = op - L
        t_open = utc[post]
        v30 = b["v"][post:end][utc[post:end] < t_open + 30 * MIN].sum()
        hist = vol30_hist[typ]
        vol30 = v30 / np.mean(hist[-20:]) if len(hist) >= 20 else np.nan
        hist.append(v30)
        small = abs(G) < MIN_G[(inst, typ)] or G == 0
        if small:
            skip(typ, "small")
        if D not in S.index:
            skip(typ, "nosession"); continue
        sd = S.loc[D]
        si = S.index.get_loc(D)
        assert sd["last_i"] <= pre < post  # features from bars before the post-bar open
        atr = sd["ATR"]
        wk = sd["wkH"] - sd["wkL"]
        wkstart = morn - pd.Timedelta(days=morn.dayofweek)
        hw = any((wkstart + pd.Timedelta(days=j)) in hol for j in range(5))
        r = dict(date=D, type=typ, small=int(small), t_open=pd.Timestamp(t_open), L=L, open=op, G=G, M=op + G,
                 atr=atr, gap_atr=abs(G) / atr, gap_sign=int(np.sign(G)), dow=D.dayofweek,
                 ret_1d=sd["ret1"], ret_5d=sd["ret5"],
                 range_regime=(sd["H"] - sd["L"]) / sd["ATR_prev"], gap_vs_wk=abs(G) / wk if wk > 0 else np.nan,
                 holiday_week=int(hw), vol30=vol30, n_bars=end - post, post=post, end=end)
        asia = utc[post:end] < utc_ns(morn, 3, 0)
        r["asia_range"] = (b["h"][post:end][asia].max() - b["l"][post:end][asia].min()) / abs(G) if asia.any() else np.nan
        open_ = (D > DEV_END) and sealed
        if not open_ and G != 0:
            outcomes(b, r, post, end, morn, op, G, L)
        rows.append(r)
    E = pd.DataFrame(rows)
    return E, skips, S


def outcomes(b, r, post, end, morn, op, G, L):
    utc = b["utc"]
    up = G > 0
    M = op + G
    bucket_ends = {"60m": utc[post] + 60 * MIN, "03:00": utc_ns(morn, 3, 0), "08:00": utc_ns(morn, 8, 0),
                   "09:30": utc_ns(morn, 9, 30)}
    for name, lev, need_high in (("L", L, not up), ("M", M, up)):
        ti = touch_idx(b, post, end, need_high, lev)
        assert ti == -1 or ti >= post  # outcome from bars at/after the post bar
        r[f"{name}_touch"] = int(ti >= 0)
        r[f"{name}_min"] = (utc[ti] - utc[post]) / MIN if ti >= 0 else np.nan
        r[f"{name}_hour"] = pd.Timestamp(b["loc"][ti]).hour if ti >= 0 else np.nan
        for bn, te in bucket_ends.items():
            r[f"{name}_{bn}"] = int(ti >= 0 and utc[ti] < te)
        # away direction from this level
        away_up = lev < op
        stop_i = ti if ti >= 0 else end
        if away_up:
            ext = (b["h"][post:stop_i].max() - op) if stop_i > post else 0.0
        else:
            ext = (op - b["l"][post:stop_i].min()) if stop_i > post else 0.0
        r[f"{name}_ext"] = max(ext, 0.0) / abs(G)
    # trades
    for name, lev in (("L", L), ("M", M)):
        side = int(np.sign(lev - op))
        pts, how, _ = sim(b, side, post, end, op - side * abs(G), lev)
        r[f"IMM_{name}_pts"], r[f"IMM_{name}_how"] = pts, how
        et = ext_trade(b, post, end, op, G, lev)
        r[f"EXT_{name}_pts"] = et[0] if et else np.nan
        r[f"EXT_{name}_how"] = et[1] if et else None
