"""Run PREREG_ETF.md. Output: results_etf.txt"""
import numpy as np
import pandas as pd
import etf_lib as L

OUT = "results_etf.txt"
open(OUT, "w").close()


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(s + "\n")


px, fx = L.load_all()
log("First dates:")
for k, s in {**px, **fx}.items():
    log(f"  {k:7s} {s.index[0].date()}  last {s.index[-1].date()}  n={len(s)}")

cal = px["SPY"].index
P = pd.DataFrame({k: v.reindex(cal) for k, v in px.items()})
P["CASH"] = L.cash_series(px).reindex(cal)
FXP = pd.DataFrame(fx).sort_index().ffill()
FXP = FXP[FXP.index <= cal[-1]]  # drop the incomplete current-day FX quote
spy_r = P["SPY"].pct_change()
cash_r = P["CASH"].pct_change()


def first_start(Pm, assets):
    for d in L.month_ends(Pm.index):
        if L.eligible(Pm, assets, d):
            return d


specs = {
    "GTAA_10M": (P, L.w_gtaa, L.GTAA + ["CASH"], 5, ["EW5", "SPY_BUYHOLD"]),
    "SECTOR_MOM_3": (P, L.w_sector, L.SECT + ["SPY", "CASH"], 5, ["EW9", "SPY_BUYHOLD"]),
    "DUAL_MOM": (P, L.w_dual, ["SPY", "EFA", "IEF", "CASH"], 5, ["EW5", "SPY_BUYHOLD"]),
    "FX_TREND_200": (FXP, L.w_fx, L.FX, 3, ["EW7_FX", "SPY_BUYHOLD"]),
}
bench_rules = {"EW5": (L.w_equal(L.GTAA), 5), "EW9": (L.w_equal(L.SECT), 5),
               "EW7_FX": (L.w_equal(L.FX), 3), "SPY_BUYHOLD": (L.w_spy, 5)}

results = {}
for name, (Pm, rule, assets, bps, benches) in specs.items():
    start = first_start(Pm, assets)
    chk = [d for d in L.month_ends(Pm.index) if d >= start][::24][:8]
    L.lookahead_check(Pm, rule, chk)
    df = L.backtest(Pm, rule, assets, start, bps)
    results[name] = {"_": df}
    for b in benches:
        br, bb = bench_rules[b]
        Pb = P if b == "SPY_BUYHOLD" else Pm
        results[name][b] = L.backtest(Pb, br, None, start, bb, rebalance=(b != "SPY_BUYHOLD"))
    log(f"\n{name}: start {start.date()} (first month-end with all assets >= 300 days), lookahead asserts passed on {len(chk)} dates")


def per(df, a, b):
    m = (df.index >= a) & (df.index <= b)
    return df[m]


PER = {"IS": (pd.Timestamp("1900-01-01"), L.IS_END), "OOS": (pd.Timestamp("2017-01-01"), pd.Timestamp("2100-01-01")),
       "ALL": (pd.Timestamp("1900-01-01"), pd.Timestamp("2100-01-01"))}
hdr = f"{'':22s}{'period':5s} {'start':>10s} {'CAGR':>7s} {'vol':>6s} {'Sharpe':>6s} {'t':>6s} {'maxDD':>7s} {'turn/yr':>7s} {'cost/yr':>8s} {'cash%d':>6s} {'cashAvg':>7s} {'cash100':>7s} {'corrSPY':>7s}"
M = {}
for name, d in results.items():
    log("\n" + "=" * 120 + f"\n{name}\n" + hdr)
    fxmode = name == "FX_TREND_200"
    for lab, df in [(name, d["_"])] + [(b, v) for b, v in d.items() if b != "_"]:
        ex = not (fxmode and lab != "SPY_BUYHOLD")
        for p, (a, b) in PER.items():
            m = L.metrics(per(df, a, b), cash_r, spy_r, excess=ex)
            M[(name, lab, p)] = m
            if m:
                log(f"{lab:22s}{p:5s} {str(m['start']):>10s} {m['CAGR']:7.2%} {m['vol']:6.2%} {m['Sharpe']:6.2f} {m['t']:6.2f} "
                    f"{m['maxDD']:7.2%} {m['turn_yr']:7.2f} {m['cost_yr']:8.4%} {m['cash_days']:6.1%} {m['cash_avg']:7.1%} "
                    f"{m['cash_full']:7.1%} {m['corr_spy']:7.2f}")
    Y = pd.DataFrame({lab: L.by_year(df["ret"]) for lab, df in [(name, d["_"])] + [(b, v) for b, v in d.items() if b != "_"]})
    log("Net return by year:\n" + Y.to_string(float_format=lambda x: f"{x:7.2%}"))
    if fxmode:
        df = d["_"]
        for p, (a, b) in PER.items():
            q = per(df, a, b)
            log(f"FX legs {p}: long-leg sum {q.long_pnl.sum():+.2%}  short-leg sum {q.short_pnl.sum():+.2%}  (simple sums of daily leg returns)")

log("\n" + "=" * 120 + "\nPASS CHECKLIST (OOS)")
match = {"GTAA_10M": "EW5", "SECTOR_MOM_3": "EW9", "DUAL_MOM": "EW5", "FX_TREND_200": "EW7_FX"}
for name, bname in match.items():
    s, b = M[(name, name, "OOS")], M[(name, bname, "OOS")]
    df = per(results[name]["_"], *PER["OOS"])
    bd = per(results[name][bname], *PER["OOS"])
    mid = df.index[0] + (df.index[-1] - df.index[0]) / 2
    h1 = (1 + df.ret[df.index < mid]).prod() - 1
    h2 = (1 + df.ret[df.index >= mid]).prod() - 1
    ys = L.by_year(df.ret)
    yb = L.by_year(bd.ret)
    best = (ys - yb).idxmax()
    ex = name != "FX_TREND_200"

    def shp(r):
        e = r - cash_r.reindex(r.index).fillna(0) if ex else r
        return e.mean() / e.std() * np.sqrt(252)
    s_drop, b_drop = shp(df.ret[df.index.year != best]), shp(bd.ret[bd.index.year != best])
    c = {"Sharpe>0.5": s["Sharpe"] > 0.5, f"Sharpe>{bname}": s["Sharpe"] > b["Sharpe"],
         "both halves>0": h1 > 0 and h2 > 0, "most years>0": (ys > 0).mean() > 0.5,
         f"maxDD>= {bname}": s["maxDD"] >= b["maxDD"], f"ex-best-year({best}) Sharpe>bench": s_drop > b_drop}
    ok = all(c.values())
    log(f"\n{name} vs {bname}: " + " | ".join(f"{k}:{'Y' if v else 'N'}" for k, v in c.items()) + f"  -> {'PASS' if ok else 'FAIL'}")
    log(f"  Sharpe {s['Sharpe']:.2f} vs {b['Sharpe']:.2f}; CAGR {s['CAGR']:.2%} vs {b['CAGR']:.2%}; maxDD {s['maxDD']:.2%} vs {b['maxDD']:.2%}; "
        f"H1 {h1:+.2%} H2 {h2:+.2%}; yrs+ {(ys > 0).sum()}/{len(ys)}; worst yr {ys.idxmin()} {ys.min():+.2%}; "
        f"ex-{best} Sharpe {s_drop:.2f} vs {b_drop:.2f}; turnover {s['turn_yr']:.2f}/yr cost {s['cost_yr']:.3%}/yr; "
        f"cash days {s['cash_days']:.1%} avg cash {s['cash_avg']:.1%}")
log("\nFX carry/swap NOT modelled.")
