"""Diversified TSMOM test per PREREG_MULTI.md. Writes results_multi.txt."""
import pathlib, sys
import numpy as np, pandas as pd

SYMS = "ES NQ RTY YM ZN ZB ZF GC SI HG CL NG 6E 6J 6B 6A ZC ZS ZW".split()
CLASS = {**{s: "equities" for s in "ES NQ RTY YM".split()}, **{s: "rates" for s in "ZN ZB ZF".split()},
         **{s: "metals" for s in "GC SI HG".split()}, **{s: "energy" for s in "CL NG".split()},
         **{s: "fx" for s in "6E 6J 6B 6A".split()}, **{s: "ags" for s in "ZC ZS ZW".split()}}
D = pathlib.Path("data_multi"); OOS = pd.Timestamp("2019-01-01")
TGT, CAP, BPS, VW, MINOBS = 0.10, 4.0, 2e-4, 60, 252
out_lines = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); out_lines.append(s)

# ---------- load ----------
close, roll = {}, {}
for s in SYMS:
    f = D / f"{s}_1d.csv"
    if not f.exists():
        p(f"{s}: MISSING"); continue
    df = pd.read_csv(f)
    df["date"] = pd.to_datetime(df["ts_event"], utc=True).dt.tz_convert(None).dt.normalize()
    nsun = int((df["date"].dt.day_of_week == 6).sum())
    df = df[df["date"].dt.day_of_week < 5]  # drop UTC-Sunday 1-2h stub bars (folded into Monday's return)
    df = df.sort_values("date").drop_duplicates("date", keep="last").set_index("date")
    close[s] = df["close"].astype(float)
    roll[s] = df["instrument_id"].ne(df["instrument_id"].shift()) & df["instrument_id"].shift().notna()
    p(f"{s}: {len(df)} bars {df.index[0].date()} -> {df.index[-1].date()}, roll days {int(roll[s].sum())}, sunday stubs dropped {nsun}")
syms = list(close)
C = pd.DataFrame(close).sort_index()
R = np.log(C / C.ffill().shift()).where(C.notna())       # log return vs previous own bar
RL = pd.DataFrame(roll).reindex(C.index).fillna(False).astype(bool)
n_zero = int((RL & R.notna()).sum().sum())
R = R.mask(RL, 0.0)
obs = R.notna().cumsum()                                  # own return observations so far
R = R.fillna(0.0)
SR = np.expm1(R)                                          # simple returns
p(f"roll days zeroed: {n_zero}  | calendar days {len(C)} {C.index[0].date()} -> {C.index[-1].date()}")
dow = C.index.to_series()
reb = dow.groupby(dow.dt.to_period("W")).transform("max").eq(dow).values  # last trading day of week
reb_dates = C.index[reb]

# ---------- signals (known at close t) ----------
cum = R.cumsum()
def mom(n): return np.sign(cum - cum.shift(n))
Cf = C.ffill()
SIG = {"TSMOM_12M": mom(252),
       "TSMOM_BLEND": (mom(21) + mom(63) + mom(252)) / 3.0,
       "TREND_SMA": np.sign(Cf - Cf.rolling(200).mean()),
       "EQUAL_WEIGHT_LONG": pd.DataFrame(1.0, index=C.index, columns=syms)}
elig = obs >= MINOBS

# ---------- weights at rebalance dates ----------
sig_vol = SR.rolling(VW).std() * np.sqrt(252)
def weights(sig):
    W = pd.DataFrame(np.nan, index=C.index, columns=syms)
    idx = {d: i for i, d in enumerate(C.index)}
    for d in reb_dates:
        i = idx[d]
        if i < VW: continue
        ok = elig.loc[d] & sig.loc[d].notna() & sig_vol.loc[d].gt(0)
        raw = pd.Series(0.0, index=syms)
        raw[ok] = sig.loc[d][ok] / sig_vol.loc[d][ok]
        if raw.abs().sum() == 0:
            W.loc[d] = 0.0; continue
        cov = SR.iloc[i - VW + 1:i + 1].cov().values * 252
        pv = float(np.sqrt(raw.values @ cov @ raw.values))
        w = raw * (TGT / pv) if pv > 0 else raw * 0
        g = w.abs().sum()
        if g > CAP: w *= CAP / g
        W.loc[d] = w
    W = W.ffill().fillna(0.0)
    return W.shift(1).fillna(0.0)    # weights decided at close t apply to return t+1

def run(sig):
    W = weights(sig)
    gross = (W * SR)
    dW = W.diff().abs(); dW.iloc[0] = W.iloc[0].abs()
    cost = dW * BPS + RL.astype(float) * W.abs() * 2 * BPS
    net_i = gross - cost
    return net_i.sum(1), W, dW, net_i

def stats(r, W, dW):
    n = len(r); mu, sd = r.mean(), r.std()
    nav = (1 + r).cumprod(); dd = (nav / nav.cummax() - 1).min()
    return dict(ret=mu * 252, vol=sd * np.sqrt(252), sharpe=mu / sd * np.sqrt(252) if sd > 0 else np.nan,
                t=mu / (sd / np.sqrt(n)) if sd > 0 else np.nan, maxdd=dd,
                lev=W.abs().sum(1).mean() if W is not None else 1.0,
                turn=dW.sum(1).sum() / (n / 252) if dW is not None else 0.0, n=n)

es = SR["ES"]
res = {}
for name, sig in SIG.items():
    net, W, dW, net_i = run(sig)
    start = W.abs().sum(1).gt(0).idxmax()
    res[name] = (net.loc[start:], W.loc[start:], dW.loc[start:], net_i.loc[start:])
start0 = res["EQUAL_WEIGHT_LONG"][0].index[0]
res["ES_BUY_HOLD"] = (es.loc[start0:], None, None, None)

def fmt(d): return (f"ret {d['ret']:+7.2%} vol {d['vol']:6.2%} SR {d['sharpe']:+5.2f} t {d['t']:+5.2f} "
                    f"maxDD {d['maxdd']:7.2%} lev {d['lev']:4.2f} turn/yr {d['turn']:6.1f} n {d['n']}")
summary = {}
for name, (r, W, dW, ni) in res.items():
    p(f"\n===== {name} =====  (first trade {r.index[0].date()})")
    oos_dates = r.index[r.index >= OOS]; mid = oos_dates[len(oos_dates) // 2]
    parts = {"IS": r.index < OOS, "OOS": r.index >= OOS, "ALL": np.ones(len(r), bool),
             "OOS_H1": (r.index >= OOS) & (r.index < mid), "OOS_H2": r.index >= mid}
    summary[name] = {}
    for k, m in parts.items():
        d = stats(r[m], None if W is None else W[m], None if dW is None else dW[m])
        summary[name][k] = d
        p(f"{k:7s} {fmt(d)}")
    p(f"corr to ES daily (ALL): {r.corr(es.loc[r.index]):+.3f}  OOS: {r[r.index>=OOS].corr(es.loc[r.index][r.index>=OOS]):+.3f}")
    yr = r.groupby(r.index.year).apply(lambda x: (1 + x).prod() - 1)
    p("net by year: " + "  ".join(f"{y}:{v:+.1%}" for y, v in yr.items()))
    if ni is not None:
        for k, m in [("IS", ni.index < OOS), ("OOS", ni.index >= OOS), ("ALL", slice(None))]:
            cc = ni[m].T.groupby(pd.Series(CLASS)).sum().T.mean() * 252
            p(f"class contrib ann. ({k}): " + "  ".join(f"{c}:{v:+.2%}" for c, v in cc.items()))

# ---------- verdict ----------
p("\n===== PASS BAR =====")
ew = summary["EQUAL_WEIGHT_LONG"]["OOS"]["sharpe"]
variants = ["TSMOM_12M", "TSMOM_BLEND", "TREND_SMA"]
breadth = sum(summary[v]["OOS"]["sharpe"] > 0 for v in variants)
p(f"breadth: {breadth}/3 variants with OOS Sharpe > 0 -> {'OK' if breadth >= 2 else 'FAIL'}; EW_LONG OOS SR {ew:+.2f}")
for v in variants:
    s = summary[v]
    c = {"OOS SR>0.5": s["OOS"]["sharpe"] > 0.5, "OOS t>2": s["OOS"]["t"] > 2,
         "IS SR>0": s["IS"]["sharpe"] > 0, "OOS SR>0": s["OOS"]["sharpe"] > 0,
         "OOS_H1>0": s["OOS_H1"]["sharpe"] > 0, "OOS_H2>0": s["OOS_H2"]["sharpe"] > 0,
         "beats EW": s["OOS"]["sharpe"] > ew, "breadth": breadth >= 2}
    p(f"{v:12s} {'PASS' if all(c.values()) else 'FAIL'}  " + " ".join(f"{k}={'Y' if x else 'N'}" for k, x in c.items())
      + f"  maxDD(OOS) {s['OOS']['maxdd']:.1%}")
pathlib.Path("results_multi.txt").write_text("\n".join(out_lines) + "\n")
