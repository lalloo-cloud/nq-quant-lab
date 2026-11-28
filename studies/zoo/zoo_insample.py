"""Steps 2-3 of PREREG_ZOO.md: in-sample zoo, permutation family-wise test, decoys, ES replication.
Hold-out dates are dropped before ANY statistic is computed."""
import json
import os
import sys

import numpy as np
import pandas as pd

import zoo_lib as z

B = 2000
OUT = os.path.join(z.HERE, "results_zoo.txt")
lines = []


def P(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    lines.append(s)


def bh(p):
    p = np.asarray(p)
    m = len(p)
    o = np.argsort(p)
    q = p[o] * m / np.arange(1, m + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(m)
    out[o] = np.minimum(q, 1)
    return out


def main():
    d = z.build_all(force="--rebuild" in sys.argv)
    data = {}
    for inst in ("NQ", "ES"):
        tg = d[inst]["targets"]
        keep = tg.index <= z.IS_END
        data[inst] = {
            "dates": tg.index[keep],
            "pts": tg[keep],
            "I": {t: z.indicator(d[inst]["labels"][t][keep]) for t in z.TARGETS},
        }
    nq = data["NQ"]
    D = len(nq["dates"])
    pv = z.PV["NQ"]
    P(f"=== FEATURE ZOO — IN-SAMPLE (NQ) {nq['dates'].min().date()} .. {nq['dates'].max().date()}  sessions={D}")
    P(f"N = {4*2*80 + 4} rules (640 conditional incl. 104 decoy + 4 ALWAYS_LONG nulls). Cost $19/RT, NQ $20/pt.")

    # net $ per target/direction
    nets = {}
    for t in z.TARGETS:
        g = nq["pts"][t].values * pv
        nets[(t, "LONG")] = g - z.COST
        nets[(t, "SHORT")] = -g - z.COST

    P("\nNULLS (ALWAYS, in-sample)")
    for t in z.TARGETS:
        for dr in ("LONG", "SHORT"):
            n, mu, tt, s = z.rule_stats(np.ones((D, 1), bool), nets[(t, dr)], z.LAG[t])
            P(f"  ALWAYS_{dr:<5} {t:<4} n={int(n[0]):5d} net=${s[0]:>10,.0f} avg=${mu[0]:>7.1f} t={tt[0]:6.2f}")

    # observed
    rows = []
    for t in z.TARGETS:
        for dr in ("LONG", "SHORT"):
            n, mu, tt, s = z.rule_stats(nq["I"][t], nets[(t, dr)], z.LAG[t])
            for j, (f, b) in enumerate(z.BIN_LIST):
                rows.append(dict(target=t, dir=dr, feat=f, bin=b, n=int(n[j]), net=s[j], avg=mu[j], t=tt[j],
                                 decoy=f in z.DECOYS, col=j))
    R = pd.DataFrame(rows)
    R["elig"] = R["n"] >= 150
    E = R[R["elig"]].copy()
    P(f"\nEligible (n>=150): {len(E)} of 640  (decoy eligible: {int(E['decoy'].sum())} of 104)")
    P("Ineligible:", ", ".join(f"{r.target}/{r.dir}/{r.feat}={r.bin}(n={r.n})" for r in R[~R['elig']].itertuples()))

    # permutations: block-shuffle label rows in 20-session blocks
    rng = np.random.default_rng(7)
    blocks = [np.arange(i, min(i + 20, D)) for i in range(0, D, 20)]
    keys = [(t, dr) for t in z.TARGETS for dr in ("LONG", "SHORT")]
    idx_by_key = {k: E[(E["target"] == k[0]) & (E["dir"] == k[1])]["col"].values for k in keys}
    obs_abs = np.concatenate([np.abs(E[(E["target"] == k[0]) & (E["dir"] == k[1])]["t"].values) for k in keys])
    E = pd.concat([E[(E["target"] == k[0]) & (E["dir"] == k[1])] for k in keys])
    maxT = np.empty(B)
    ge = np.zeros(len(E))
    for b in range(B):
        perm = np.concatenate([blocks[i] for i in rng.permutation(len(blocks))])
        tb = []
        for k in keys:
            Ip = nq["I"][k[0]][perm][:, idx_by_key[k]]
            _, _, tt, _ = z.rule_stats(Ip, nets[k], z.LAG[k[0]])
            tb.append(np.abs(tt))
        tb = np.concatenate(tb)
        maxT[b] = tb.max()
        ge += tb >= obs_abs
        if (b + 1) % 250 == 0:
            print(f"  perm {b+1}/{B}", flush=True)
    E["p_fw"] = [(1 + (maxT >= a).sum()) / (B + 1) for a in obs_abs]
    E["p_marg"] = (1 + ge) / (B + 1)
    E["q_bh"] = bh(E["p_marg"].values)
    E = E.sort_values("t", key=np.abs, ascending=False).reset_index(drop=True)
    E["rank"] = np.arange(1, len(E) + 1)

    P(f"\nPermutation null of max|t| over {len(E)} eligible rules (B={B}, 20-session blocks): "
      f"median={np.median(maxT):.2f}  95%={np.quantile(maxT, .95):.2f}  99%={np.quantile(maxT, .99):.2f}")
    P(f"Fraction eligible rules with marginal p<0.05: {(E['p_marg']<0.05).mean()*100:.1f}%   "
      f"BH q<0.05: {(E['q_bh']<0.05).sum()}   q<0.10: {(E['q_bh']<0.10).sum()}")

    dec = E[E["decoy"]]
    dec_rate = (dec["p_marg"] < 0.05).mean()
    dec_fw = (dec["p_fw"] < 0.05).sum()
    P(f"\nDECOYS: eligible={len(dec)}  marginal p<0.05 rate={dec_rate*100:.1f}% (limit 10%)  "
      f"family p<0.05: {dec_fw}  best decoy rank={dec['rank'].min()} of {len(E)}  "
      f"median decoy rank={int(dec['rank'].median())}")
    P("  top decoys:")
    for r in dec.head(5).itertuples():
        P(f"    #{r.rank:<4} {r.target}/{r.dir}/{r.feat}={r.bin} n={r.n} t={r.t:.2f} p_marg={r.p_marg:.3f} p_fw={r.p_fw:.3f}")
    nondec = E[~E["decoy"]]
    P(f"  non-decoy marginal p<0.05 rate={(nondec['p_marg']<0.05).mean()*100:.1f}%")

    P("\nTOP 40 RULES BY |t| (in-sample)")
    P(f"  {'rk':>3} {'target':<4} {'dir':<5} {'feature=bin':<18} {'n':>5} {'net$':>10} {'avg$':>7} {'t':>6} {'p_marg':>7} {'q_bh':>6} {'p_fw':>6}")
    for r in E.head(40).itertuples():
        P(f"  {r.rank:>3} {r.target:<4} {r.dir:<5} {r.feat+'='+r.bin:<18} {r.n:>5} {r.net:>10,.0f} {r.avg:>7.1f} "
          f"{r.t:>6.2f} {r.p_marg:>7.4f} {r.q_bh:>6.3f} {r.p_fw:>6.3f}{'  DECOY' if r.decoy else ''}")

    invalid = dec_fw > 0 or dec_rate > 0.10
    surv = E[E["p_fw"] < 0.05]
    P(f"\nFAMILY-WISE SURVIVORS (p_fw<0.05): {len(surv)}")
    result = {"invalid": bool(invalid), "survivors": [], "es_pass": []}
    if invalid:
        P("DECOY CHECK FAILED -> PROCEDURE INVALID. STOP.")
    else:
        P("Decoy check passed.")
        es = data["ES"]
        for r in surv.itertuples():
            j = r.col
            x = nets[(r.target, r.dir)]
            sh, dd, yr = z.daily_metrics(nq["dates"], nq["I"][r.target][:, j], x)
            P(f"\n  SURVIVOR {r.target}/{r.dir}/{r.feat}={r.bin}: n={r.n} net=${r.net:,.0f} avg=${r.avg:.1f} t={r.t:.2f} "
              f"Sharpe={sh:.2f} maxDD=${dd:,.0f} p_fw={r.p_fw:.4f} q={r.q_bh:.4f}")
            P("    net by year: " + "  ".join(f"{y}:{v:,.0f}" for y, v in yr.items()))
            g = es["pts"][r.target].values * z.PV["ES"]
            xe = g - z.COST if r.dir == "LONG" else -g - z.COST
            n2, mu2, t2, s2 = z.rule_stats(es["I"][r.target][:, [j]], xe, z.LAG[r.target])
            sh2, dd2, yr2 = z.daily_metrics(es["dates"], es["I"][r.target][:, j], xe)
            ok = s2[0] > 0 and t2[0] > 2
            P(f"    ES: n={int(n2[0])} net=${s2[0]:,.0f} avg=${mu2[0]:.1f} t={t2[0]:.2f} Sharpe={sh2:.2f} "
              f"maxDD=${dd2:,.0f} -> {'PASS' if ok else 'FAIL'}")
            P("    ES net by year: " + "  ".join(f"{y}:{v:,.0f}" for y, v in yr2.items()))
            rec = dict(target=r.target, dir=r.dir, feat=r.feat, bin=r.bin, col=int(j), t_is=float(r.t))
            result["survivors"].append(rec)
            if ok:
                result["es_pass"].append(rec)
        P(f"\nES-REPLICATED SURVIVORS: {len(result['es_pass'])}")

    P("\nALL ELIGIBLE RULES (sorted by |t|)")
    for r in E.itertuples():
        P(f"  {r.rank:>3} {r.target}/{r.dir}/{r.feat}={r.bin} n={r.n} net={r.net:.0f} t={r.t:.3f} "
          f"p_marg={r.p_marg:.4f} q={r.q_bh:.4f} p_fw={r.p_fw:.4f}{' DECOY' if r.decoy else ''}")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(os.path.join(z.CACHE, "is_result.json"), "w") as fh:
        json.dump(result, fh, indent=1)
    E.to_csv(os.path.join(z.CACHE, "is_rules.csv"), index=False)


if __name__ == "__main__":
    main()
