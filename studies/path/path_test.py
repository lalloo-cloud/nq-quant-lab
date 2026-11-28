"""PREREG_PATH.md pipeline. Default: DEV + permutation + ES (stages 1-4).
--holdout: stage 5, once, only for REAL variants that passed 1-4."""
import json
import os
import sys

import numpy as np
import pandas as pd

import path_lib as P

OUT = os.path.join(P.HERE, "results_path.txt")
RES = os.path.join(P.CACHE, "dev_result.json")
HO_MARK = os.path.join(P.CACHE, "holdout_done.flag")
NPERM = 1000
lines = []


def say(s=""):
    print(s, flush=True)
    lines.append(s)


def run_variant(F, fits, inst, dmask):
    s, info = P.sides(fits, F["y"], len(F["y"]))
    daily = P.pnl(s, F["pts"], P.PV[inst])
    m = P.metrics(F["dates"][dmask], daily[dmask], s[dmask])
    return s, daily, m, info


def report(name, F, s, daily, m, info, dmask):
    say(P.fmt(name, m))
    d = F["dates"][dmask]
    h1 = d <= P.H1_END
    say(f"   halves: H1=${daily[dmask][h1].sum():,.0f}  H2=${daily[dmask][~h1].sum():,.0f}   "
        f"long days={int((s[dmask] > 0).sum())} short days={int((s[dmask] < 0).sum())}")
    say("   net by year: " + "  ".join(f"{y}:{v:,.0f}" for y, v in m["yr"].items()))
    if info:
        for Y, L, sizes in info:
            say(f"   fit {Y}: test sizes={list(sizes)} train leans=" +
                " ".join(f"[n={n} mu={mu*1e4:+.1f}bp t={t:+.2f} {'L' if sd>0 else 'S' if sd<0 else '-'}]"
                         for n, mu, t, sd in L))


def perm_t(F, fits, inst, dmask, rng):
    n = len(F["y"])
    blocks = [np.arange(i, min(i + 20, n)) for i in range(0, n, 20)]
    ts = np.empty(NPERM)
    for b in range(NPERM):
        idx = np.concatenate([blocks[i] for i in rng.permutation(len(blocks))])
        Fp = dict(F, y=F["y"][idx], pts=F["pts"][idx])
        _, _, m, _ = run_variant(Fp, fits, inst, dmask)
        ts[b] = m["t"]
    return ts


def build(inst, W, decoy, end):
    F = P.features(P.load_days(inst), W, decoy)
    keep = F["dates"] <= end
    F = {k: v[keep] for k, v in F.items()}
    return F


def dev():
    years = range(2018, 2024)
    res = {}
    say("=== PATH DAY-TYPE CLUSTERING — DEV 2018-01..2023-11 (walk-forward, yearly refit). Costs $19 RT.")
    say("Variants: REAL_60, REAL_90, DECOY_60, DECOY_90; nulls ALWAYS_LONG_60/90. k=4, PCA=3, lean |t|>1.5.")
    rng = np.random.default_rng(11)
    store = {}
    for W in (60, 90):
        for decoy in (False, True):
            name = f"{'DECOY' if decoy else 'REAL'}_{W}"
            F = build("NQ", W, decoy, P.DEV_END)
            fits = P.fit_assign(F, years)
            dmask = F["dates"] >= P.DEV_START
            s, daily, m, info = run_variant(F, fits, "NQ", dmask)
            say()
            report(name, F, s, daily, m, info, dmask)
            ts = perm_t(F, fits, "NQ", dmask, rng)
            pval = (1 + (np.abs(ts) >= abs(m["t"])).sum()) / (NPERM + 1)
            say(f"   permutation ({NPERM} block-shuffles of outcomes): |t_null| 50%={np.median(np.abs(ts)):.2f} "
                f"95%={np.quantile(np.abs(ts), .95):.2f}  p(|t_null|>=|t|)={pval:.3f}")
            store[name] = dict(m=m, d=F["dates"][dmask], daily=daily[dmask], p=pval)
            if not decoy:
                one = np.ones(len(F["y"]), int)
                dn = P.pnl(one, F["pts"], P.PV["NQ"])
                mn = P.metrics(F["dates"][dmask], dn[dmask], one[dmask])
                say(); report(f"ALWAYS_LONG_{W}", F, one, dn, mn, None, dmask)
                store[f"ALWAYS_LONG_{W}"] = dict(m=mn)
    say("\n=== PASS BAR (REAL only, stop at first failure)")
    passed = []
    for W in (60, 90):
        name = f"REAL_{W}"
        st = store[name]
        m, d, daily = st["m"], st["d"], st["daily"]
        h1 = d <= P.H1_END
        yrs = pd.Series(daily, index=d).groupby(d.year).sum()
        s1 = (m["net"] > 0 and m["t"] > 2.5 and daily[h1].sum() > 0 and daily[~h1].sum() > 0
              and (yrs > 0).sum() >= 4)
        say(f"{name}: 1) DEV net>0, t>2.5, both halves>0, >=4/6 yrs>0: "
            f"net={m['net']:,.0f} t={m['t']:.2f} H1={daily[h1].sum():,.0f} H2={daily[~h1].sum():,.0f} "
            f"yrs+={int((yrs > 0).sum())}/6 -> {'PASS' if s1 else 'FAIL'}")
        if not s1:
            continue
        nl = store[f"ALWAYS_LONG_{W}"]["m"]
        s2 = m["avg"] > nl["avg"] and m["sharpe"] > nl["sharpe"]
        say(f"   2) beats ALWAYS_LONG: avg {m['avg']:.1f} vs {nl['avg']:.1f}, Sharpe {m['sharpe']:.2f} vs "
            f"{nl['sharpe']:.2f} -> {'PASS' if s2 else 'FAIL'}")
        if not s2:
            continue
        dt = store[f"DECOY_{W}"]["m"]["t"]
        s3 = abs(dt) < 1.5
        say(f"   3) DECOY_{W} |t|={abs(dt):.2f} < 1.5 -> {'PASS' if s3 else 'FAIL'}")
        if not s3:
            continue
        Fe = build("ES", W, False, P.DEV_END)
        fe = P.fit_assign(Fe, years)
        dm = Fe["dates"] >= P.DEV_START
        se, de, me, ie = run_variant(Fe, fe, "ES", dm)
        say(); report(f"ES_REAL_{W}", Fe, se, de, me, ie, dm)
        s4 = me["net"] > 0 and me["t"] > 1.5
        say(f"   4) ES net>0, t>1.5: net={me['net']:,.0f} t={me['t']:.2f} -> {'PASS' if s4 else 'FAIL'}")
        if s4:
            passed.append(W)
    say(f"\nREAL variants passing stages 1-4: {['REAL_%d' % w for w in passed] or 'none'}")
    if not passed:
        say("HOLD-OUT NOT OPENED. VERDICT: NO EDGE.")
    with open(RES, "w") as fh:
        json.dump({"passed": passed}, fh)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def holdout():
    if os.path.exists(HO_MARK):
        sys.exit("hold-out already run once; refusing.")
    passed = json.load(open(RES))["passed"]
    if not passed:
        sys.exit("no variant passed stages 1-4; hold-out stays sealed.")
    open(HO_MARK, "w").write("done")
    say("\n=== HOLD-OUT 2023-12-01..end (run once)")
    for W in passed:
        F = build("NQ", W, False, pd.Timestamp("2100-01-01"))
        fits = P.fit_assign(F, range(2018, 2027))
        hm = F["dates"] > P.DEV_END
        s, daily, m, info = run_variant(F, fits, "NQ", hm)
        report(f"HOLDOUT_REAL_{W}", F, s, daily, m, [i for i in info if i[0] >= 2023], hm)
        ok = m["net"] > 0 and m["t"] > 2
        say(f"   5) hold-out net>0, t>2 -> {'PASS' if ok else 'FAIL'}")
    with open(OUT, "a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    holdout() if "--holdout" in sys.argv else dev()
