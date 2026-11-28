"""Gap continuation trades (PREREG_GAPCONT.md). Reuses gap_lib events and simulator."""
import numpy as np
import pandas as pd

import gap_lib as g

VARIANTS = ["C1_MIRROR", "C2_MIRROR_1H", "C3_HOLD_1H", "C4_RUN"]


def cut_60(utc, post, end):
    """exclusive end index: bars starting before open + 60 min, never beyond the window."""
    e60 = int(np.searchsorted(utc, utc[post] + 60 * g.MIN, side="left"))
    e60 = min(e60, end)
    assert post < e60 <= end
    return e60


def cont_event(b, post, end, L, op, G):
    side = int(np.sign(G))
    assert side != 0
    M = op + G
    no_tgt = np.inf * side  # never reached
    e60 = cut_60(b["utc"], post, end)
    out = {}
    for name, tgt, e in (("C1_MIRROR", M, end), ("C2_MIRROR_1H", M, e60),
                         ("C3_HOLD_1H", no_tgt, e60), ("C4_RUN", no_tgt, end)):
        pts, how, xi = g.sim(b, side, post, e, L, tgt)
        assert post <= xi < e  # exit uses only bars at/after the entry bar, inside the window
        out[name] = (pts, how)
    return out


def cont_trades(inst, E, allow_holdout=False):
    b = g.load_bars(inst)
    rows = []
    for r in E.itertuples():
        if r.date > g.DEV_END and not allow_holdout:
            raise AssertionError("hold-out event passed without allow_holdout")
        assert b["o"][r.post] == r.open and b["c"][r.post - 1] == r.L  # same bars as event build
        res = cont_event(b, r.post, r.end, r.L, r.open, r.G)
        row = dict(date=r.date, type=r.type, G=r.G, side=int(np.sign(r.G)))
        for v, (pts, how) in res.items():
            row[f"{v}_net"] = pts * g.PV[inst] - g.COST
            row[f"{v}_how"] = how
        rows.append(row)
    return pd.DataFrame(rows)
