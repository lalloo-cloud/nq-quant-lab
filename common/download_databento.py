import argparse
import pathlib
import time
import warnings

warnings.filterwarnings("ignore")
import databento as db
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--symbols", default="NQ.v.0,ES.v.0")
ap.add_argument("--start", default="2015-01-01")
ap.add_argument("--end", default="2026-11-25")
a = ap.parse_args()

client = db.Historical()
base = dict(dataset="GLBX.MDP3", schema="ohlcv-1m", stype_in="continuous")

edges, t, end = [], pd.Timestamp(a.start), pd.Timestamp(a.end)
while t < end:
    edges.append(t)
    t = t + pd.DateOffset(months=3)
edges.append(end)
pairs = list(zip(edges[:-1], edges[1:]))

out = pathlib.Path("data")
(out / "chunks").mkdir(parents=True, exist_ok=True)


def fetch(sym, s, e):
    for attempt in range(5):
        try:
            return client.timeseries.get_range(
                symbols=[sym], start=s.strftime("%Y-%m-%d"), end=e.strftime("%Y-%m-%d"), **base
            ).to_df()
        except Exception as ex:
            print(f"   retry {attempt + 1}: {str(ex)[:90]}")
            time.sleep(5 * (attempt + 1))
    raise SystemExit(f"Giving up on {sym} {s.date()} -> {e.date()}. Run the script again to resume.")


for sym in [x.strip() for x in a.symbols.split(",")]:
    name = sym.split(".")[0]
    files = []
    for s, e in pairs:
        p = out / "chunks" / f"{name}_{s:%Y%m%d}.csv"
        if not p.exists():
            df = fetch(sym, s, e)
            if len(df) == 0:
                print(f"{name} {s.date()} -> {e.date()}: EMPTY (skipped)")
                continue
            df.to_csv(p)
            print(f"{name} {s.date()} -> {e.date()}: {len(df):,} bars")
        else:
            print(f"{name} {s.date()}: already done")
        files.append(p)

    final, total, first = out / f"{name}_1m.csv", 0, True
    with open(final, "w", newline="") as f:
        for p in files:
            with open(p, newline="") as g:
                header = g.readline()
                if first:
                    f.write(header)
                    first = False
                for line in g:
                    f.write(line)
                    total += 1
    print(f"saved {final}  ({total:,} bars)\n")
