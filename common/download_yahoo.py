"""Download free daily NQ and ES futures history from Yahoo Finance.

Run:  python download_yahoo.py
Output: data/NQ_daily.csv, data/ES_daily.csv

Note: Yahoo's NQ=F / ES=F are stitched continuous front-month series. Fine for a
daily baseline; NOT good enough for intraday work (Yahoo only keeps ~7 days of
1-minute bars and ~730 days of 1-hour bars), which is why we buy 1-minute data.
"""
import pathlib

import pandas as pd
import yfinance as yf

out = pathlib.Path("data")
out.mkdir(exist_ok=True)

for name, ticker in [("NQ", "NQ=F"), ("ES", "ES=F")]:
    df = yf.download(ticker, start="2000-01-01", interval="1d",
                     auto_adjust=False, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.dropna(subset=["Close"])
    df.to_csv(out / f"{name}_daily.csv")
    print(f"{name}: {len(df)} daily bars, {df.index.min().date()} -> {df.index.max().date()}")
