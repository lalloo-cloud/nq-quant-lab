"""Make fake 1-minute NQ-like data to TEST the harness (never trade on this).

  python make_synthetic.py data_fake/noise_1m.csv 0      # pure noise: harness must find NOTHING
  python make_synthetic.py data_fake/edge_1m.csv 1.0     # planted edge: harness must FIND it
  python make_synthetic.py data_fake/mom_1m.csv 0 0.3    # planted minute momentum: scalp_test must find MOM5, not REV5
"""
import sys

import numpy as np
import pandas as pd

out, edge = sys.argv[1], float(sys.argv[2])
phi = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0  # minute-to-minute momentum (for scalp_test)
rng = np.random.default_rng(7)
days = pd.bdate_range("2019-01-02", "2024-12-31")
price = 9000.0
s = 0.0004  # per-minute vol
frames = []
for d in days:
    idx = pd.date_range(f"{d.date()} 09:30", periods=390, freq="min", tz="America/New_York")
    r = rng.normal(0, s, 390)
    if phi:
        for i in range(1, 390):
            r[i] += phi * r[i - 1]
    # overnight gap
    gap = rng.normal(0, 0.004)
    p0 = price * np.exp(gap)
    r1 = np.exp(np.cumsum(r[:30])[-1] + gap) - 1  # ~ prev close -> 09:59 close
    r[360:] += edge * np.sign(r1) * s * 0.35     # planted afternoon drift
    closes = p0 * np.exp(np.cumsum(r))
    opens = np.concatenate([[p0], closes[:-1]])
    spread = np.abs(rng.normal(0, s * 0.5, 390)) * closes
    df = pd.DataFrame({
        "open": opens, "high": np.maximum(opens, closes) + spread,
        "low": np.minimum(opens, closes) - spread, "close": closes,
        "volume": rng.integers(50, 500, 390), "instrument_id": 1}, index=idx.tz_convert("UTC"))
    frames.append(df)
    price = closes[-1]
pd.concat(frames).to_csv(out)
print("wrote", out)
