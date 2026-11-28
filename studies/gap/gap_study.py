"""PREREG_GAP.md: Round 0 event study, Round 1 rules, Round 2 one-shot ML (DEV only; hold-out sealed)."""
import os

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

import gap_lib as g

OUT = os.path.join(g.HERE, "results_gap.txt")
lines = []


def say(s=""):
    print(s, flush=True)
    lines.append(str(s))


def tstats(x):
    x = np.asarray(x, float)
    n = len(x)
    if n < 2 or x.std(ddof=1) == 0:
        return 0.0
    return x.mean() / (x.std(ddof=1) / np.sqrt(n))


def perf(dates, net, years_span):
    s = pd.Series(np.asarray(net, float), index=pd.DatetimeIndex(dates)).sort_index()
    n = len(s)
    if n < 2:
        return dict(n=n, net=s.sum(), avg=np.nan, win=np.nan, pf=np.nan, t=0.0, sharpe=0.0, maxdd=0.0,
                    yr=s.groupby(s.index.year).sum(), s=s)
    w, l = s[s > 0].sum(), -s[s < 0].sum()
    eq = s.cumsum()
    return dict(n=n, net=s.sum(), avg=s.mean(), win=100 * (s > 0).mean(), pf=w / l if l > 0 else np.inf,
                t=tstats(s), sharpe=s.mean() / s.std(ddof=1) * np.sqrt(n / years_span),
                maxdd=(eq - eq.cummax()).min(), yr=s.groupby(s.index.year).sum(), s=s)


def fmt(name, m):
    return (f"  {name:<22} n={m['n']:5d} net=${m['net']:>10,.0f} avg=${m['avg']:>7.1f} win={m['win']:5.1f}% "
            f"PF={m['pf']:5.2f} t={m['t']:6.2f} Sharpe={m['sharpe']:5.2f} maxDD=${m['maxdd']:>9,.0f}")


def yrs(m):
    return "    by year: " + "  ".join(f"{y}:{v:,.0f}" for y, v in m["yr"].items())


def es_agreement(E, other):
    o = other.set_index(["date", "type"])[["G", "atr"]]
    k = list(zip(E["date"], E["type"]))
    og = o.reindex(k)
    E = E.copy()
    E["es_same_sign"] = np.where(og["G"].isna().values, np.nan,
                                 (np.sign(og["G"].values) == E["gap_sign"].values).astype(float))
    with np.errstate(divide="ignore", invalid="ignore"):
        rel = ((og["G"].abs() / og["atr"]).values) / E["gap_atr"].values
    E["es_rel_size"] = np.where(np.isfinite(rel), rel, np.nan)
    return E


def round0(E):
    say("\n================ ROUND 0 — EVENT STUDY (NQ, DEV) ================")
    rng = np.random.default_rng(1)
    buckets = ["60m", "03:00", "08:00", "09:30"]
    for typ in ("NWOG", "DWOG"):
        X = E[E["type"] == typ]
        n = len(X)
        say(f"\n{typ}: n={n}  median |G|={X['G'].abs().median():.1f} pts  median |G|/ATR={X['gap_atr'].median():.3f}  "
            f"gap-up share={(X['G'] > 0).mean():.2f}")
        say(f"  {'bucket':<7} {'P(L)':>6} {'P(M)':>6} {'diff':>7} {'p_perm':>8} {'p_bonf':>7}   "
            f"{'P(L)|up':>8} {'P(M)|up':>8} {'P(L)|dn':>8} {'P(M)|dn':>8}")
        for bk in buckets:
            d = (X[f"L_{bk}"] - X[f"M_{bk}"]).values.astype(float)
            obs = d.mean()
            flips = rng.choice([-1.0, 1.0], size=(5000, n))
            null = (flips * d).mean(1)
            p = (1 + (np.abs(null) >= abs(obs) - 1e-12).sum()) / 5001
            up, dn = X[X["G"] > 0], X[X["G"] < 0]
            say(f"  {bk:<7} {X[f'L_{bk}'].mean():6.3f} {X[f'M_{bk}'].mean():6.3f} {obs:+7.3f} {p:8.4f} {min(1, 8 * p):7.4f}   "
                f"{up[f'L_{bk}'].mean():8.3f} {up[f'M_{bk}'].mean():8.3f} {dn[f'L_{bk}'].mean():8.3f} {dn[f'M_{bk}'].mean():8.3f}")
        say("  PATH (touched events):")
        for lev in ("L", "M"):
            T = X[X[f"{lev}_touch"] == 1]
            ext = T[f"{lev}_ext"]
            say(f"    {lev}: n={len(T)}  median ext-away before touch={ext.median():.2f}|G|  "
                f"share ext>=0.5|G|={(ext >= .5).mean():.2f}  share ext>=1|G|={(ext >= 1).mean():.2f}  "
                f"median min-to-touch={T[f'{lev}_min'].median():.0f}  touched in first bar={(T[f'{lev}_min'] == 0).mean():.2f}")
            h = T[f"{lev}_hour"].value_counts(normalize=True).reindex(
                [18, 19, 20, 21, 22, 23, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9]).fillna(0)
            say("      touch hour ET: " + " ".join(f"{int(k)}:{v:.2f}" for k, v in h.items()))
        say("  FAILURE (not touched by 09:30):")
        for lev in ("L", "M"):
            F = X[X[f"{lev}_touch"] == 0]
            T = X[X[f"{lev}_touch"] == 1]
            say(f"    {lev}: unfilled n={len(F)} ({len(F)/n:.2f})  median run-away={F[f'{lev}_ext'].median():.2f}|G|  "
                f"share run-away>2|G|={(F[f'{lev}_ext'] > 2).mean():.2f}")
            cols = ["gap_atr", "range_regime", "vol30", "asia_range"]
            say("      median filled vs unfilled: " + "  ".join(
                f"{c}={T[c].median():.3f}/{F[c].median():.3f}" for c in cols))
            say(f"      share gap-up {(T['G']>0).mean():.2f}/{(F['G']>0).mean():.2f}  prior-wk up "
                f"{(T['ret_5d']>0).mean():.2f}/{(F['ret_5d']>0).mean():.2f}  holiday-wk "
                f"{T['holiday_week'].mean():.2f}/{F['holiday_week'].mean():.2f}")
            if typ == "DWOG":
                fr = X.groupby("dow")[f"{lev}_touch"].mean()
                say("      fill rate by DOW (0=Mon): " + " ".join(f"{k}:{v:.2f}" for k, v in fr.items()))
            q = pd.qcut(X["gap_atr"], 5, labels=False, duplicates="drop")
            fr = X.groupby(q)[f"{lev}_touch"].mean()
            say("      fill rate by gap_atr quintile: " + " ".join(f"Q{int(k)+1}:{v:.2f}" for k, v in fr.items()))


def check_pass(name, m, mc, mes, halves, minyears, nyears, extra_ok=True, extra_txt=""):
    s = m["s"]
    h1 = s[s.index <= halves].sum()
    h2 = s[s.index > halves].sum()
    ypos = int((m["yr"] > 0).sum())
    c = [("net>0", m["net"] > 0), ("t>2.7", m["t"] > 2.7), ("H1>0", h1 > 0), ("H2>0", h2 > 0),
         (f"yrs>0 >= {minyears}/{nyears} ({ypos})", ypos >= minyears),
         (f"control net {mc['net']:,.0f} <= 0.5*real", m["net"] > 0 and mc["net"] <= 0.5 * m["net"]),
         (f"ES net {mes['net']:,.0f} >0 & t {mes['t']:.2f} >2", mes["net"] > 0 and mes["t"] > 2)]
    if extra_txt:
        c.insert(0, (extra_txt, extra_ok))
    ok = all(v for _, v in c)
    say(f"  PASS BAR {name}: H1=${h1:,.0f} H2=${h2:,.0f}")
    for k, v in c:
        say(f"     [{'x' if v else ' '}] {k}")
    say(f"     -> {'PASS' if ok else 'FAIL'}")
    return ok


def round1(E, ES):
    say("\n================ ROUND 1 — RULES (DEV 2015-01..2023-11), $19/trade ================")
    span = (g.DEV_END - pd.Timestamp("2015-01-01")).days / 365.25
    passed = []
    for typ in ("NWOG", "DWOG"):
        for mech in ("IMM", "EXT"):
            name = f"{typ}_{'IMMEDIATE' if mech == 'IMM' else 'EXTENSION'}"
            res = {}
            for inst, X in (("NQ", E), ("ES", ES)):
                X = X[X["type"] == typ]
                for lev in ("L", "M"):
                    Y = X[X[f"{mech}_{lev}_pts"].notna()]
                    net = Y[f"{mech}_{lev}_pts"] * g.PV[inst] - g.COST
                    res[(inst, lev)] = perf(Y["date"], net, span)
                    res[(inst, lev, "how")] = Y[f"{mech}_{lev}_how"].value_counts(normalize=True).round(2).to_dict()
            say(f"\n{name}")
            say(fmt("NQ real (to L)", res[("NQ", "L")]) + f"  exits={res[('NQ','L','how')]}")
            say(yrs(res[("NQ", "L")]))
            say(fmt("NQ control (to M)", res[("NQ", "M")]) + f"  exits={res[('NQ','M','how')]}")
            say(yrs(res[("NQ", "M")]))
            say(fmt("ES real (to L)", res[("ES", "L")]))
            say(fmt("ES control (to M)", res[("ES", "M")]))
            if check_pass(name, res[("NQ", "L")], res[("NQ", "M")], res[("ES", "L")],
                          pd.Timestamp("2019-06-30"), 5, 9):
                passed.append(name)
    return passed


FEATS = {"NWOG": ["gap_atr", "gap_sign", "ret_1d", "ret_5d", "range_regime", "gap_vs_wk", "es_same_sign",
                  "es_rel_size", "holiday_week"]}
FEATS["DWOG"] = FEATS["NWOG"][:2] + ["dow"] + FEATS["NWOG"][2:]


def ml_preds(X, typ):
    X = X[X["type"] == typ].sort_values("t_open")
    feats = FEATS[typ]
    win_end = X["t_open"] + pd.to_timedelta(X["n_bars"], unit="min")  # lower bound on window end
    preds = []
    for Y in range(2018, 2024):
        cut = pd.Timestamp(f"{Y}-01-01").tz_localize(g.TZ).tz_convert("UTC").tz_localize(None) - pd.Timedelta(hours=24)
        # window end conservatively = next 09:30 ET (<= open + 63.5h); use date-based end
        we = X["date"] + pd.to_timedelta(np.where(X["type"] == "NWOG", 3, 1), unit="D") + pd.Timedelta(hours=9, minutes=30)
        we_utc = we.dt.tz_localize(g.TZ).dt.tz_convert("UTC").dt.tz_localize(None)
        tr = X[(we_utc <= cut) & (X["date"] <= g.DEV_END)]
        te = X[(X["date"].dt.year == Y) & (X["date"] <= g.DEV_END)]
        assert (tr["t_open"].max() < te["t_open"].min())
        clf = HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05, min_samples_leaf=40,
                                             l2_regularization=1.0, early_stopping=False, random_state=0)
        clf.fit(tr[feats].values.astype(float), tr["L_09:30"].values)
        p = clf.predict_proba(te[feats].values.astype(float))[:, 1]
        preds.append(pd.DataFrame({"idx": te.index, "p": p, "year": Y, "ntrain": len(tr)}))
    P = pd.concat(preds).set_index("idx")
    return X.loc[P.index].assign(p=P["p"].values)


def round2(E, ES):
    say("\n================ ROUND 2 — ML ONE SHOT (walk-forward 2018..2023-11) ================")
    span = (g.DEV_END - pd.Timestamp("2018-01-01")).days / 365.25
    passed = []
    for typ in ("NWOG", "DWOG"):
        name = f"{typ}_ML"
        out = {}
        for inst, X in (("NQ", E), ("ES", ES)):
            Pd = ml_preds(X, typ)
            auc = roc_auc_score(Pd["L_09:30"], Pd["p"])
            sel = Pd[Pd["p"] > 0.65]
            out[inst] = dict(P=Pd, auc=auc,
                             real=perf(sel["date"], sel["IMM_L_pts"] * g.PV[inst] - g.COST, span),
                             ctrl=perf(sel["date"], sel["IMM_M_pts"] * g.PV[inst] - g.COST, span),
                             allimm=perf(Pd["date"], Pd["IMM_L_pts"] * g.PV[inst] - g.COST, span))
        o = out["NQ"]
        say(f"\n{name}: OOS events={len(o['P'])} base fill rate={o['P']['L_09:30'].mean():.3f}  "
            f"AUC NQ={o['auc']:.3f}  AUC ES={out['ES']['auc']:.3f}  selected (p>0.65)={o['real']['n']}")
        cal = o["P"].groupby(pd.cut(o["P"]["p"], [0, .2, .4, .6, .8, 1.0]))["L_09:30"].agg(["count", "mean"])
        pm = o["P"].groupby(pd.cut(o["P"]["p"], [0, .2, .4, .6, .8, 1.0]))["p"].mean()
        say("  calibration (bin: n, mean pred, realised): " + "  ".join(
            f"{iv}: {int(r['count'])}, {pm[iv]:.2f}, {r['mean']:.2f}" for iv, r in cal.iterrows() if r["count"] > 0))
        say(fmt("NQ ML real", o["real"]))
        say(yrs(o["real"]))
        say(fmt("NQ ML control", o["ctrl"]))
        say(fmt("NQ all IMMEDIATE 2018+", o["allimm"]))
        say(fmt("ES ML real", out["ES"]["real"]))
        if check_pass(name, o["real"], o["ctrl"], out["ES"]["real"], pd.Timestamp("2020-12-31"), 4, 6,
                      o["auc"] > 0.55, f"AUC {o['auc']:.3f} > 0.55"):
            passed.append(name)
    return passed


def main():
    E_all, sk, _ = g.build_events("NQ")
    ES_all, sk_es, _ = g.build_events("ES")
    E_all = es_agreement(E_all, ES_all)
    ES_all = es_agreement(ES_all, E_all)
    E_all.assign(inst="NQ").to_csv(os.path.join(g.HERE, "gap_events.csv"), index=False)
    say("=== CME OPENING GAPS — PREREG_GAP.md. Hold-out (D >= 2023-12-01) sealed: outcomes not computed.")
    for inst, s, A in (("NQ", sk, E_all), ("ES", sk_es, ES_all)):
        for typ in ("NWOG", "DWOG"):
            kept = A[(A["type"] == typ) & (A["small"] == 0)]
            say(f"{inst} {typ}: skips={s[typ]}  kept (all dates)={len(kept)}  DEV={int((kept['date'] <= g.DEV_END).sum())}  "
                f"hold-out={int((kept['date'] > g.DEV_END).sum())}")
    dev = lambda A: A[(A["small"] == 0) & (A["date"] <= g.DEV_END)].copy()
    E, ES = dev(E_all), dev(ES_all)
    round0(E)
    p1 = round1(E, ES)
    p2 = round2(E, ES)
    say(f"\nPASSED ALL DEV STAGES: {p1 + p2 or 'none'}")
    if not (p1 + p2):
        say("HOLD-OUT NOT OPENED. VERDICT: NO EDGE.")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
