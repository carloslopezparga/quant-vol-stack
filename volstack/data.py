"""Loading 1-minute BTC/USD OHLC bars.

Sources
-------
* Bitstamp 1-min bars mirrored on GitHub (ff137/bitstamp-btcusd-minute-data),
  updated daily. Default for research.
* Binance public klines (data.binance.vision zip/csv or REST), for refitting
  on the same venue the live feed uses.

Every loader returns a DataFrame indexed by the UTC minute *open* time with
columns open, high, low, close, volume and no missing minutes.
"""
from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

BITSTAMP_LATEST_URL = (
    "https://raw.githubusercontent.com/ff137/bitstamp-btcusd-minute-data/"
    "main/data/updates/btcusd_bitstamp_1min_latest.csv"
)
# Market data without an account: Binance has a host only for that. The other one says no from some countries.
BINANCE_REST = ("https://data-api.binance.vision/api/v3/klines", "https://api.binance.com/api/v3/klines")


def _finalize(df: pd.DataFrame) -> pd.DataFrame:
    df = df[["open", "high", "low", "close", "volume"]].astype(float)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    full = pd.date_range(df.index[0], df.index[-1], freq="1min", tz="UTC")
    df = df.reindex(full)
    # forward-fill missing minutes with flat candles (zero volume)
    df["close"] = df["close"].ffill()
    for c in ("open", "high", "low"):
        df[c] = df[c].fillna(df["close"])
    df["volume"] = df["volume"].fillna(0.0)
    df.index.name = "time"
    return df


def load_bitstamp_csv(path_or_url: str | os.PathLike = BITSTAMP_LATEST_URL) -> pd.DataFrame:
    """Load the ff137 Bitstamp CSV (columns: timestamp,open,high,low,close,volume)."""
    raw = pd.read_csv(path_or_url)
    raw.index = pd.to_datetime(raw["timestamp"], unit="s", utc=True)
    return _finalize(raw)


def load_binance_kline_files(paths: list[str | os.PathLike]) -> pd.DataFrame:
    """Load Binance kline files (csv or zip from data.binance.vision, 1m interval).

    Binance switched spot timestamps to microseconds in 2025; both ms and us are handled.
    """
    frames = []
    for p in paths:
        p = Path(p)
        if p.suffix == ".zip":
            with zipfile.ZipFile(p) as z:
                name = z.namelist()[0]
                buf = io.BytesIO(z.read(name))
            df = pd.read_csv(buf, header=None)
        else:
            df = pd.read_csv(p, header=None)
        if not str(df.iloc[0, 0]).isdigit():  # header row present
            df = df.iloc[1:]
        df = df.iloc[:, :6]
        df.columns = ["open_time", "open", "high", "low", "close", "volume"]
        t = df["open_time"].astype(np.int64)
        unit = "us" if t.iloc[0] > 10**14 else "ms"
        df.index = pd.to_datetime(t, unit=unit, utc=True)
        frames.append(df)
    return _finalize(pd.concat(frames))


def _binance_rows(symbol: str, interval: str, count: int) -> list:
    """The last `count` klines, the one in progress included."""
    import requests

    def ask(params: dict) -> list:
        for url in BINANCE_REST:
            try:
                r = requests.get(url, params=params, timeout=10)
                r.raise_for_status()
                return r.json()
            except requests.RequestException:
                if url == BINANCE_REST[-1]:
                    raise
        return []

    out, end = [], None
    while count > len(out):
        params = {"symbol": symbol, "interval": interval, "limit": min(1000, count - len(out))}
        if end is not None:
            params["endTime"] = end
        rows = ask(params)
        if not rows:
            break
        out = rows + out
        end = rows[0][0] - 1
    return out


def fetch_binance_recent(minutes: int = 1500, symbol: str = "BTCUSDT") -> pd.DataFrame:
    """Recent 1-min klines from Binance REST (used to warm up the live model)."""
    df = pd.DataFrame(_binance_rows(symbol, "1m", minutes)).iloc[:, :6]
    df.columns = ["open_time", "open", "high", "low", "close", "volume"]
    df.index = pd.to_datetime(df["open_time"].astype(np.int64), unit="ms", utc=True)
    return _finalize(df)


def fetch_binance_seconds(seconds: int = 3000, symbol: str = "BTCUSDT") -> list[tuple[float, float]]:
    """(time, price) at the end of each of the last seconds, as if we had been listening."""
    return [(row[0] / 1000.0 + 0.999, float(row[4])) for row in _binance_rows(symbol, "1s", seconds)]
