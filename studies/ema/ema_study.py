"""EMA touch study. Usage: py ema_study.py build|r0|r1|r2   (see PREREG_EMA.md)"""
import os
import sys
import numpy as np
import pandas as pd
from scipy.stats import norm
import ema_lib as E

OUT = "results_ema.txt"
EV = os.path.join(E.CACHE, "events.pkl")
SYMS = ["NQ", "ES"]


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(s + "\n")


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    w = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - w, c + w


def prepared():
    d = {s: E.load_bars(s) for s in SYMS}
    P = {s: {tf: E.prep(d[s][tf], tf) for tf in E.TFS} for s in SYMS}
    return d, P


def build():
    d, P = prepared()
    allev = []
    for s in SYMS:
        for tf in E.TFS:
            es_b = P["ES"][tf] if s == "NQ" else None
            for n in E.LINES:
                e = E.events(P[s][tf], n, es_b)
                e["sym"], e["tf"], e["N"] = s, tf, n
                allev.append(e)
            ns = 8 if tf == "5m" else 15
            E.check_no_lookahead(P[s][tf], 200, tf, es_b, nsample=ns)
            print(s, tf, "lookahead checks passed")
    ev = pd.concat(allev, ignore_index=True)
    ev.loc[~ev["dev"], "label"] = None  # hold-out sealed
    pd.to_pickle(ev, EV)
    out = ev.copy()
    out["time"] = out["time"].astype(str)
    out.to_csv("ema_events.csv", index=False)
    print("rolls NQ", d["NQ"]["rolls"], "ES", d["ES"]["rolls"], "events", len(ev), "dev", int(ev["dev"].sum()))


def load_ev():
    return pd.read_pickle(EV)


def add_bins(ev):
    ev = ev.copy()
    cont = ["vol_ratio", "approach_speed", "dist20", "slope20", "vol_regime", "body_frac", "wick_toward", "es_div"]
    for (s, tf), g in ev.groupby(["sym", "tf"]):
        dv = g[g["dev"]]
        for f in cont:
            if dv[f].notna().sum() == 0:
                continue
            q1, q2 = dv[f].quantile([1 / 3, 2 / 3]).values
            b = np.where(g[f] <= q1, "T1", np.where(g[f] <= q2, "T2", "T3")).astype(object)
            b[g[f].isna().values] = None
            ev.loc[g.index, f + "_bin"] = b
            ev.loc[g.index, f + "_cuts"] = f"{q1:.3g}|{q2:.3g}"
    ev["tod_bin"] = ev["tod"].map(dict(enumerate(E.TOD)))
    ev["consec_bin"] = np.where(ev["consec"] <= 1, "0-1", np.where(ev["consec"] <= 3, "2-3", "4+"))
    return ev


# ---------------- ROUND 0 ----------------
def r0():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs("ema_plots", exist_ok=True)
    ev = add_bins(load_ev())
    dv = ev[ev["dev"]]
    log("=" * 90, "\nROUND 0 - EVENT STUDY (DEV 2015-01..2023-11)\n" + "=" * 90)
    d, P = prepared()
    log(f"Rolls: NQ {d['NQ']['rolls']}, ES {d['ES']['rolls']}. Bars NQ " +
        ", ".join(f"{tf}={len(d['NQ'][tf])}" for tf in E.TFS))
    for s in SYMS:
        log(f"\n[{s}] events per line (non-ambiguous used for P; Wilson 95% CI)")
        log(f"{'tf':4s} {'N':>4s} {'events':>7s} {'ambig':>6s} {'P(BOUNCE)':>22s} {'P(BREAK)':>22s} {'P(NONE)':>22s}")
        for tf in E.TFS:
            for n in E.LINES:
                g = dv[(dv.sym == s) & (dv.tf == tf) & (dv.N == n)]
                na = (g.label == "AMBIGUOUS").sum()
                gg = g[g.label != "AMBIGUOUS"]
                m = len(gg)
                cells = []
                for lab in ["BOUNCE", "BREAK", "NONE"]:
                    k = (gg.label == lab).sum()
                    lo, hi = wilson(k, m)
                    cells.append(f"{k / m:.3f} [{lo:.3f},{hi:.3f}]")
                log(f"{tf:4s} {n:4d} {len(g):7d} {na:6d} " + " ".join(f"{c:>22s}" for c in cells))
    # permutation tests
    log("\nPermutation test: P_B(200) - mean P_B(placebos), 5000 shuffles of line identity, Bonferroni x3")
    rng = np.random.default_rng(0)
    for s in SYMS:
        for tf in E.TFS:
            g = dv[(dv.sym == s) & (dv.tf == tf) & (dv.label != "AMBIGUOUS")]
            y = (g.label == "BOUNCE").values.astype(float)
            grp = pd.Categorical(g.N, categories=E.LINES).codes
            cnt = np.bincount(grp, minlength=5)

            def stat(gr):
                m = np.bincount(gr, weights=y, minlength=5) / cnt
                return m[0] - m[1:].mean()
            obs = stat(grp)
            null = np.array([stat(rng.permutation(grp)) for _ in range(5000)])
            p = (np.sum(np.abs(null) >= abs(obs)) + 1) / 5001
            log(f"  {s} {tf:4s} diff={obs:+.4f}  p={p:.4f}  p_bonf={min(1, 3 * p):.4f}  "
                f"{'SIGNIFICANT' if 3 * p < 0.05 else 'not significant'}")
    # event-time paths
    log("\nEvent-time path (mean s*(close[t+k]-close[t])/ATR): value at k=+6, +12, +24")
    ks = np.arange(-24, 25)
    for s in SYMS:
        for tf in E.TFS:
            c = P[s][tf]["close"].values
            curves = {}
            for n in E.LINES:
                g = dv[(dv.sym == s) & (dv.tf == tf) & (dv.N == n)]
                t, sd, a = g.i.values, g.side.values, g.atr.values
                t = t[(t + 24) < len(c)]
                M = sd[:len(t), None] * (c[t[:, None] + ks] - c[t][:, None]) / a[:len(t), None]
                curves[n] = (M.mean(0), M.std(0) / np.sqrt(len(t)))
            pm = np.mean([curves[n][0] for n in E.LINES[1:]], axis=0)
            pse = np.sqrt(np.mean([curves[n][1] ** 2 for n in E.LINES[1:]], axis=0) / 4)
            m2, se2 = curves[200]
            j = {k: list(ks).index(k) for k in [6, 12, 24]}
            log(f"  {s} {tf:4s} EMA200 " + " ".join(f"k{k}={m2[v]:+.3f}" for k, v in j.items()) +
                "  | placebo avg " + " ".join(f"k{k}={pm[v]:+.3f}" for k, v in j.items()) +
                "  | diff " + " ".join(f"k{k}={m2[v] - pm[v]:+.3f}(se {np.hypot(se2[v], pse[v]):.3f})" for k, v in j.items()))
            fig, ax = plt.subplots(figsize=(8, 4.5))
            ax.fill_between(ks, m2 - 2 * se2, m2 + 2 * se2, color="#1f5fa8", alpha=.2, lw=0)
            ax.plot(ks, m2, color="#1f5fa8", lw=2, label="EMA 200")
            ax.fill_between(ks, pm - 2 * pse, pm + 2 * pse, color="#888", alpha=.2, lw=0)
            ax.plot(ks, pm, color="#555", lw=1.5, ls="--", label="placebo avg (150/175/225/250)")
            ax.axvline(0, color="#999", lw=.8)
            ax.axhline(0, color="#999", lw=.8)
            ax.set_xlabel("bars from touch")
            ax.set_ylabel("cum. move in ATR (+ = away from line, approach side)")
            ax.set_title(f"{s} {tf}: mean path around touch (DEV), ±2 SE")
            ax.legend(frameon=False)
            for sp in ["top", "right"]:
                ax.spines[sp].set_visible(False)
            fig.tight_layout()
            fig.savefig(f"ema_plots/ema_path_{s}_{tf}.png", dpi=120)
            plt.close(fig)
    # feature tables (NQ primary, ES summary of flags)
    feats = [f for f in E.FEATS]
    for s in SYMS:
        log(f"\n[{s}] Feature bins: EMA200 vs pooled placebos (P(B) = bounce rate over non-ambiguous events)")
        for tf in E.TFS:
            g = dv[(dv.sym == s) & (dv.tf == tf) & (dv.label != "AMBIGUOUS")]
            rows = []
            for f in feats:
                col = f + "_bin"
                if g[col].notna().sum() == 0:
                    continue
                for bn in sorted(g[col].dropna().unique()):
                    a = g[(g.N == 200) & (g[col] == bn)]
                    p_ = g[(g.N != 200) & (g[col] == bn)]
                    if len(a) == 0 or len(p_) == 0:
                        continue
                    pa, pp = (a.label == "BOUNCE").mean(), (p_.label == "BOUNCE").mean()
                    ka, kp = (a.label == "BOUNCE").sum(), (p_.label == "BOUNCE").sum()
                    pool = (ka + kp) / (len(a) + len(p_))
                    se = np.sqrt(pool * (1 - pool) * (1 / len(a) + 1 / len(p_)))
                    z = (pa - pp) / se if se > 0 else 0
                    rows.append(dict(feat=f, bin=bn, cuts=g[f + "_cuts"].iloc[0] if f + "_cuts" in g and pd.notna(g[f + "_cuts"].iloc[0]) else "",
                                     n200=len(a), PB200=pa, PK200=(a.label == "BREAK").mean(),
                                     nPl=len(p_), PBpl=pp, PKpl=(p_.label == "BREAK").mean(), z=z,
                                     p=2 * norm.sf(abs(z))))
            T = pd.DataFrame(rows)
            thr = 0.05 / len(T)
            T["flag"] = np.where(T.p < thr, "***", "")
            log(f"\n  {s} {tf}  (flag *** = p < 0.05/{len(T)})")
            log(T.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
            T.to_csv(f"ema_cache/feat_{s}_{tf}.csv", index=False)


# ---------------- ROUND 1 ----------------
def stats(net, times):
    net = np.asarray(net, float)
    m = ~np.isnan(net)
    times = pd.DatetimeIndex(np.asarray(times)[m])
    if times.tz is None:
        times = times.tz_localize("UTC").tz_convert("America/New_York")
    net = net[m]
    n = len(net)
    if n < 3:
        return dict(n=n)
    sd = net.std(ddof=1)
    w, l = net[net > 0].sum(), -net[net < 0].sum()
    return dict(n=n, tot=net.sum(), avg=net.mean(), t=net.mean() / (sd / np.sqrt(n)) if sd > 0 else 0,
                win=100 * (net > 0).mean(), pf=w / l if l > 0 else np.inf, net=net, times=times)


def fmt(st):
    if st.get("n", 0) < 3:
        return f"n={st.get('n', 0)} too few"
    return (f"n={st['n']:6d} tot=${st['tot']:>11,.0f} avg=${st['avg']:>7.2f} t={st['t']:6.2f} "
            f"win={st['win']:4.1f}% PF={st['pf']:4.2f}")


def yearly(st):
    return pd.Series(st["net"], index=st["times"]).groupby(st["times"].year).sum()


def check_pass(st, placebo_avgs, es_st, h1_end, years_needed, years):
    if st.get("n", 0) < 3:
        return {}, False
    s = pd.Series(st["net"], index=st["times"])
    h1, h2 = s[s.index < h1_end].sum(), s[s.index >= h1_end].sum()
    y = s.groupby(s.index.year).sum().reindex(years, fill_value=0)
    c = {"t>3 & net>0": st["avg"] > 0 and st["t"] > 3,
         "both halves >0": h1 > 0 and h2 > 0,
         f">= {years_needed}/{len(years)} yrs >0": (y > 0).sum() >= years_needed,
         "beats placebo avg $/trade": st["avg"] > np.mean(placebo_avgs),
         "ES same sign & t>2": es_st.get("n", 0) >= 3 and np.sign(es_st["avg"]) == np.sign(st["avg"]) and es_st["t"] > 2}
    c["_detail"] = f"H1=${h1:,.0f} H2=${h2:,.0f} yrs+={(y > 0).sum()}/{len(years)} placebo_avg=${np.mean(placebo_avgs):.2f}"
    return c, all(v for k, v in c.items() if not k.startswith("_"))


def r1():
    ev = load_ev()
    dv = ev[ev["dev"]]
    d, P = prepared()
    log("=" * 90, "\nROUND 1 - FADE RULE SIMULATION (DEV, $19 RT, stop beyond line 1 ATR, R=1 ATR, 24-bar time exit)\n" + "=" * 90)
    h1_end = pd.Timestamp("2019-06-16", tz="America/New_York")
    years = list(range(2015, 2024))
    res = {}
    for s in SYMS:
        for tf in E.TFS:
            for k in [1, 2]:
                for n in E.LINES:
                    g = dv[(dv.sym == s) & (dv.tf == tf) & (dv.N == n)]
                    pts = E.simulate(P[s][tf], g, k, "fade")
                    res[(s, tf, k, n)] = stats(pts * E.PV[s] - E.COST, g.time.values)
    for s in SYMS:
        log(f"\n[{s}]")
        for tf in E.TFS:
            for k in [1, 2]:
                for n in E.LINES:
                    tag = "EMA200 " if n == 200 else f"plac{n}"
                    log(f"  {tf:4s} {k}R {tag:8s} {fmt(res[(s, tf, k, n)])}")
    log("\nNQ EMA200 net $ by year")
    Y = pd.DataFrame({f"{tf}_{k}R": yearly(res[("NQ", tf, k, 200)]) for tf in E.TFS for k in [1, 2]}).round(0)
    log(Y.to_string())
    log("\nPASS CHECKLIST (NQ EMA200, 6 variants)")
    anyp = False
    for tf in E.TFS:
        for k in [1, 2]:
            st = res[("NQ", tf, k, 200)]
            c, ok = check_pass(st, [res[("NQ", tf, k, n)]["avg"] for n in E.LINES[1:]],
                               res[("ES", tf, k, 200)], h1_end, 5, years)
            anyp |= ok
            log(f"  {tf} {k}R: " + " | ".join(f"{a}:{'Y' if b else 'N'}" for a, b in c.items() if not a.startswith('_'))
                + f"  -> {'PASS' if ok else 'FAIL'}   ({c['_detail']}; ES avg=${res[('ES', tf, k, 200)]['avg']:.2f} t={res[('ES', tf, k, 200)]['t']:.2f})")
    log(f"\nROUND 1 RESULT: {'at least one PASS' if anyp else 'no variant passes'}")


# ---------------- ROUND 2 ----------------
def r2():
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import roc_auc_score, brier_score_loss
    ev = load_ev()
    dv = ev[ev["dev"]].copy()
    d, P = prepared()
    log("=" * 90, "\nROUND 2 - ML (one shot). Walk-forward 2018..2023-11, 24-bar embargo, thresholds 0.60/0.40\n" + "=" * 90)
    h1_end = pd.Timestamp("2021-01-01", tz="America/New_York")
    years = list(range(2018, 2024))
    res, aucs = {}, {}
    for s in SYMS:
        feats = [f for f in E.FEATS if not (s == "ES" and f == "es_div")]
        cat = [f == "tod" for f in feats]
        for tf in E.TFS:
            idx = P[s][tf].index
            for n in E.LINES:
                g = dv[(dv.sym == s) & (dv.tf == tf) & (dv.N == n)].reset_index(drop=True)
                prob = np.full(len(g), np.nan)
                for Y_ in years:
                    y0 = pd.Timestamp(f"{Y_}-01-01", tz="America/New_York")
                    y1 = pd.Timestamp(f"{Y_ + 1}-01-01", tz="America/New_York")
                    first = int(np.searchsorted(idx, y0))
                    tr = g[(g.time < y0) & (g.i <= first - 1 - 24) & g.label.isin(["BOUNCE", "BREAK"])]
                    te = (g.time >= y0) & (g.time < y1)
                    assert tr.i.max() + 24 < first and (g[te].i >= first).all()
                    m = HistGradientBoostingClassifier(max_depth=3, max_leaf_nodes=8, learning_rate=0.05, max_iter=150,
                                                       min_samples_leaf=200, l2_regularization=10.0, max_features=1.0,
                                                       early_stopping=False, random_state=42, categorical_features=cat)
                    m.fit(tr[feats].values, (tr.label == "BOUNCE").astype(int).values)
                    prob[te.values] = m.predict_proba(g.loc[te, feats].values)[:, 1]
                g["p"] = prob
                oos = g[g.p.notna()]
                lab = oos[oos.label.isin(["BOUNCE", "BREAK"])]
                yb = (lab.label == "BOUNCE").astype(int).values
                aucs[(s, tf, n)] = (roc_auc_score(yb, lab.p), brier_score_loss(yb, lab.p), len(lab), yb.mean(), lab)
                fade = oos[oos.p > 0.60]
                brk = oos[oos.p < 0.40]
                pf = E.simulate(P[s][tf], fade, 2, "fade") * E.PV[s] - E.COST
                pb = E.simulate(P[s][tf], brk, 2, "break") * E.PV[s] - E.COST
                net = np.r_[pf, pb]
                tm = np.r_[fade.time.values, brk.time.values]
                o = np.argsort(tm)
                res[(s, tf, n)] = stats(net[o], tm[o])
                res[(s, tf, n)]["nf"], res[(s, tf, n)]["nb"] = len(fade), len(brk)
    for s in SYMS:
        log(f"\n[{s}] OOS AUC / Brier (BOUNCE vs BREAK), trading result")
        for tf in E.TFS:
            for n in E.LINES:
                a, b, nl, br, _ = aucs[(s, tf, n)]
                st = res[(s, tf, n)]
                tag = "EMA200 " if n == 200 else f"plac{n}"
                log(f"  {tf:4s} {tag:8s} AUC={a:.4f} Brier={b:.4f} (base {br:.3f}, n={nl})  fade={st.get('nf', 0)} break={st.get('nb', 0)}  {fmt(st)}")
    log("\nCalibration (NQ EMA200, OOS, deciles of predicted P(BOUNCE))")
    for tf in E.TFS:
        lab = aucs[("NQ", tf, 200)][4]
        q = pd.qcut(lab.p, 10, duplicates="drop")
        cal = lab.assign(y=(lab.label == "BOUNCE").astype(int)).groupby(q, observed=True).agg(pred=("p", "mean"), obs=("y", "mean"), n=("y", "size"))
        log(f"  {tf}:\n" + cal.to_string(float_format=lambda x: f"{x:.3f}"))
    log("\nPASS CHECKLIST (NQ EMA200, 3 variants)")
    anyp = False
    for tf in E.TFS:
        st = res[("NQ", tf, 200)]
        c, ok = check_pass(st, [res[("NQ", tf, n)].get("avg", 0) for n in E.LINES[1:]], res[("ES", tf, 200)], h1_end, 4, years)
        if c:
            c["AUC>0.55"] = aucs[("NQ", tf, 200)][0] > 0.55
            ok = ok and c["AUC>0.55"]
        anyp |= ok
        log(f"  {tf}: " + " | ".join(f"{a}:{'Y' if b else 'N'}" for a, b in c.items() if not a.startswith('_'))
            + f" -> {'PASS' if ok else 'FAIL'}  ({c.get('_detail', '')})")
    log(f"\nROUND 2 RESULT: {'at least one PASS' if anyp else 'no variant passes'}")


if __name__ == "__main__":
    {"build": build, "r0": r0, "r1": r1, "r2": r2}[sys.argv[1]]()
