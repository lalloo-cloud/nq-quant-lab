"""ETF / FX tactical strategies (PREREG_ETF.md)."""
import os
import numpy as np
import pandas as pd

DATA = "data_etf"
ETFS = ["SPY", "EFA", "EEM", "IEF", "TLT", "DBC", "GLD", "VNQ", "BIL", "SHY"]
SECT = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
FX = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"]
GTAA = ["SPY", "EFA", "IEF", "DBC", "VNQ"]
MIN_HIST = 300
IS_END = pd.Timestamp("2016-12-31")


def fetch(tk, fname):
    p = os.path.join(DATA, fname + ".csv")
    if os.path.exists(p):
        return pd.read_csv(p, index_col=0, parse_dates=True)["close"]
    import yfinance as yf
    os.makedirs(DATA, exist_ok=True)
    df = yf.download(tk, period="max", auto_adjust=True, progress=False)
    s = df["Close"]
    if isinstance(s, pd.DataFrame):
        s = s.iloc[:, 0]
    s = s.dropna()
    s.index = pd.DatetimeIndex(s.index).tz_localize(None).normalize()
    s.rename("close").to_frame().to_csv(p)
    return s.rename("close")


def load_all():
    px = {t: fetch(t, t) for t in ETFS + SECT}
    fx = {}
    for t in FX:
        s = fetch(t + "=X", t)
        fx[t] = s[s > 0]
    return px, fx


def cash_series(px):
    """Spliced CASH price: BIL returns where available, SHY before."""
    bil, shy = px["BIL"], px["SHY"]
    r = shy.pct_change()
    rb = bil.pct_change()
    r = r.where(~r.index.isin(rb.dropna().index), rb.reindex(r.index))
    r = r.combine_first(rb)
    return (1 + r.fillna(0)).cumprod().rename("CASH")


def month_ends(idx):
    s = pd.Series(idx, index=idx)
    return [pd.Timestamp(x) for x in s.groupby([idx.year, idx.month]).last().values]


def eligible(P, assets, t):
    return all(P[a].loc[:t].notna().sum() >= MIN_HIST for a in assets)


def ret_n(s, n):
    s = s.dropna()
    return s.iloc[-1] / s.iloc[-1 - n] - 1


def sma(s, n):
    return s.dropna().iloc[-n:].mean()


# ---- weight rules: receive data truncated at signal day t ----
def w_gtaa(D):
    w = {}
    for a in GTAA:
        w[a] = 0.2 if D[a].dropna().iloc[-1] > sma(D[a], 210) else 0.0
    w["CASH"] = 1 - sum(w.values())
    return w


def w_sector(D):
    if D["SPY"].dropna().iloc[-1] < sma(D["SPY"], 210):
        return {"CASH": 1.0}
    r = pd.Series({a: ret_n(D[a], 126) for a in SECT}).sort_values(ascending=False)
    return {a: 1 / 3 for a in r.index[:3]}


def w_dual(D):
    rs, re, rc = ret_n(D["SPY"], 252), ret_n(D["EFA"], 252), ret_n(D["CASH"], 252)
    win, rw = ("SPY", rs) if rs >= re else ("EFA", re)
    return {win: 1.0} if rw > rc else {"IEF": 1.0}


def w_fx(D):
    R = D.pct_change(fill_method=None)
    sig, vol = {}, {}
    for a in FX:
        s = D[a].dropna()
        sig[a] = 1.0 if s.iloc[-1] > s.iloc[-200:].mean() else -1.0
        vol[a] = R[a].dropna().iloc[-60:].std() * np.sqrt(252)
    raw = pd.Series({a: sig[a] / vol[a] for a in FX})
    raw /= raw.abs().sum()
    bask = (R[FX].iloc[-60:].fillna(0) @ raw)
    sp = bask.std() * np.sqrt(252)
    c = 0.08 / sp
    w = raw * c
    g = w.abs().sum()
    if g > 3:
        w *= 3 / g
    return w.to_dict()


def w_equal(members):
    def f(D):
        el = [a for a in members if D[a].notna().sum() >= MIN_HIST]
        return {a: 1 / len(el) for a in el}
    return f


def w_spy(D):
    return {"SPY": 1.0}


def backtest(P, rule, assets, start, cost_bps, rebalance=True):
    """P: price DataFrame on the strategy calendar. Returns DataFrame: ret, cost, turnover, cash_w, plus leg P&L."""
    R = P.pct_change(fill_method=None).fillna(0.0)
    idx = P.index
    me = set(month_ends(idx))
    cols = list(P.columns)
    w = pd.Series(0.0, index=cols)
    pending = None
    out = []
    started = False
    for k, d in enumerate(idx):
        if d < start:
            continue
        r = R.loc[d]
        cost = turn = 0.0
        if pending is not None:
            turn = (pending - w).abs().sum()
            cost = turn * cost_bps / 1e4
            w = pending
            pending = None
        gross = float((w * r).sum())
        legs = w * r
        out.append((d, gross - cost, cost, turn, w.get("CASH", 0.0),
                    float(legs[w > 0].sum()), float(legs[w < 0].sum())))
        w = w * (1 + r) / (1 + gross) if (1 + gross) != 0 else w
        if d in me and (rebalance or not started):
            D = P.loc[:d]
            tgt = pd.Series(0.0, index=cols)
            for a, v in rule(D).items():
                tgt[a] = v
            pending = tgt
            started = True
    df = pd.DataFrame(out, columns=["date", "ret", "cost", "turn", "cash_w", "long_pnl", "short_pnl"]).set_index("date")
    # first row is the signal day itself (no position yet) -> drop
    return df.iloc[1:]


def lookahead_check(P, rule, dates, seed=0):
    rng = np.random.default_rng(seed)
    for t in dates:
        base = rule(P.loc[:t])
        Q = P.copy()
        fut = Q.index > t
        Q.loc[fut] = Q.loc[fut] * rng.uniform(0.5, 1.5, size=Q.loc[fut].shape)
        alt = rule(Q.loc[:t])
        assert base.keys() == alt.keys() and all(np.isclose(base[a], alt[a]) for a in base), t
        full_alt = rule(Q[Q.index <= t])
        assert all(np.isclose(base[a], full_alt[a]) for a in base)
    return True


def metrics(df, cash_ret, spy_ret, excess=True):
    r = df["ret"]
    n = len(r)
    if n < 20:
        return {}
    ex = r - cash_ret.reindex(r.index).fillna(0) if excess else r
    yrs = n / 252
    eq = (1 + r).cumprod()
    sh = ex.mean() / ex.std() * np.sqrt(252) if ex.std() > 0 else 0
    return dict(start=r.index[0].date(), end=r.index[-1].date(), CAGR=eq.iloc[-1] ** (1 / yrs) - 1,
                vol=r.std() * np.sqrt(252), Sharpe=sh, t=ex.mean() / ex.std() * np.sqrt(n),
                maxDD=(eq / eq.cummax() - 1).min(), turn_yr=df["turn"].sum() / yrs, cost_yr=df["cost"].sum() / yrs,
                cash_days=(df["cash_w"] > 1e-9).mean(), cash_avg=df["cash_w"].mean(),
                cash_full=(df["cash_w"] > 0.999).mean(),
                corr_spy=r.corr(spy_ret.reindex(r.index)), total=eq.iloc[-1] - 1)


def by_year(r):
    return (1 + r).groupby(r.index.year).prod() - 1
