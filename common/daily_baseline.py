"""Daily baselines on free Yahoo data. The hurdle every strategy must beat.

  BUY_HOLD   : just hold NQ.
  SMA200     : long NQ when yesterday's close > 200-day average, else cash.
  MOM_12M    : long NQ when the trailing 252-day return is positive, else cash.

Signals use data up to yesterday's close only (shift(1)), applied to today's return.
No costs modelled (daily trading is rare; this is a sanity check, not a bot).

Usage: python daily_baseline.py data/NQ_daily.csv
"""
import sys

import numpy as np
import pandas as pd

df = pd.read_csv(sys.argv[1], index_col=0, parse_dates=True)
close = df["Close"].astype(float)
ret = close.pct_change().fillna(0.0)

sma = close.rolling(200).mean()
sig = {
    "BUY_HOLD": pd.Series(1.0, index=close.index),
    "SMA200": (close > sma).shift(1).fillna(False).astype(float),
    "MOM_12M": (close.pct_change(252) > 0).shift(1).fillna(False).astype(float),
}


def stats(r, pos):
    eq = (1 + r).cumprod()
    yrs = len(r) / 252
    return dict(
        CAGR=100 * (eq.iloc[-1] ** (1 / yrs) - 1),
        vol=100 * r.std() * np.sqrt(252),
        sharpe=r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else 0,
        maxdd=100 * (eq / eq.cummax() - 1).min(),
        invested=100 * pos.mean(),
    )


start = close.index[260]  # skip warm-up so all three cover the same dates
print(f"{start.date()} -> {close.index[-1].date()}")
rows = {}
for k, p in sig.items():
    r = (p * ret)[start:]
    rows[k] = stats(r, p[start:])
print(pd.DataFrame(rows).T.round(2).to_string())
print("\nIf SMA200/MOM_12M can't beat BUY_HOLD's Sharpe with a smaller drawdown,"
      "\nthere is no free lunch in daily NQ trend.")
