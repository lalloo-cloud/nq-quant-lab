"""Fetch NQ.v.0 / ES.v.0 ohlcv-1d once into data_adapt\\ (cost-checked, never refetch)."""
import pathlib
import sys
import warnings

warnings.filterwarnings("ignore")
import databento as db

OUT = pathlib.Path("data_adapt")
Q = dict(dataset="GLBX.MDP3", schema="ohlcv-1d", stype_in="continuous",
         start="2010-06-06", end="2026-11-27")
SYMS = ["NQ.v.0", "ES.v.0"]

OUT.mkdir(exist_ok=True)
todo = [s for s in SYMS if not (OUT / f"{s.split('.')[0]}_1d.csv").exists()]
if not todo:
    sys.exit("cached; nothing to fetch")
client = db.Historical()
costs = {s: client.metadata.get_cost(symbols=[s], **Q) for s in todo}
total = sum(costs.values())
print("get_cost:", {k: round(v, 4) for k, v in costs.items()}, f"total ${total:.4f}")
if total > 1.0:
    sys.exit("ABORT: cost > $1")
for s in todo:
    df = client.timeseries.get_range(symbols=[s], **Q).to_df()
    p = OUT / f"{s.split('.')[0]}_1d.csv"
    df.to_csv(p)
    print(f"{s}: {len(df)} bars {df.index[0].date()} -> {df.index[-1].date()} -> {p}")
