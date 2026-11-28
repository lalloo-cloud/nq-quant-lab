import pathlib, sys, time, warnings
warnings.filterwarnings("ignore")
import databento as db

SYMS = "ES NQ RTY YM ZN ZB ZF GC SI HG CL NG 6E 6J 6B 6A ZC ZS ZW".split()
START, END = "2010-06-06", "2026-11-26"  # GLBX.MDP3 available start is 2010-06-06
OUT = pathlib.Path("data_multi"); OUT.mkdir(exist_ok=True)
base = dict(dataset="GLBX.MDP3", schema="ohlcv-1d", stype_in="continuous", start=START, end=END)
client = db.Historical()

todo = [s for s in SYMS if not (OUT / f"{s}_1d.csv").exists()]
print("to fetch:", todo)
if not todo:
    sys.exit()
costs = {}
for s in todo:
    try:
        costs[s] = client.metadata.get_cost(symbols=[f"{s}.v.0"], **base)
    except Exception as ex:
        sys.exit(f"ABORT: cost check failed for {s}: {str(ex)[:150]}")
print({k: round(v, 4) for k, v in costs.items()})
tot = sum(costs.values()); print(f"TOTAL COST ${tot:.4f}")
if tot > 3:
    sys.exit("ABORT: cost > $3")
if "--go" not in sys.argv:
    sys.exit("dry run; pass --go")
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
CH = OUT / "chunks"; CH.mkdir(exist_ok=True)
yrs = [(f"{y}-01-01" if y > 2010 else START, f"{y+1}-01-01" if y < 2026 else END) for y in range(2010, 2027)]

def job(sy):
    s, (a0, a1) = sy
    p = CH / f"{s}_{a0[:4]}.csv"
    if p.exists():
        return
    q = dict(base, start=a0, end=a1)
    for a in range(4):
        try:
            df = db.Historical().timeseries.get_range(symbols=[f"{s}.v.0"], **q).to_df()
            df.to_csv(p); print(s, a0[:4], len(df), flush=True); return
        except Exception as ex:
            print(s, a0[:4], "retry", a + 1, str(ex)[:120], flush=True); time.sleep(5 * (a + 1))
    print(s, a0[:4], "FAILED", flush=True)

with ThreadPoolExecutor(12) as ex:
    list(ex.map(job, [(s, y) for s in todo for y in yrs]))
for s in todo:
    if len(list(CH.glob(f"{s}_*.csv"))) < len(yrs):
        print(s, "INCOMPLETE chunks, rerun"); continue
    parts = []
    for f in sorted(CH.glob(f"{s}_*.csv")):
        try:
            x = pd.read_csv(f)
        except pd.errors.EmptyDataError:
            continue
        if len(x) and "ts_event" in x:
            parts.append(x)
    if not parts:
        print(s, "FAILED/EMPTY"); continue
    df = pd.concat(parts).drop_duplicates("ts_event").sort_values("ts_event")
    df.to_csv(OUT / f"{s}_1d.csv", index=False); print(s, len(df), df.ts_event.iloc[0][:10], df.ts_event.iloc[-1][:10])
