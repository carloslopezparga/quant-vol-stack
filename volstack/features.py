"""Realized-variance features from 1-minute OHLC bars.

Per-minute variance m_t uses the Garman-Klass range estimator plus the squared
open-vs-previous-close gap. With 1-second data you would instead sum squared
1-s log returns; GK on 1-min bars is the closest proxy and is far less noisy
than a single squared 1-min return.

RV_k(t) = sum of m over the last k completed minutes (k = 1, 5, 15 ... like the
tweet's RV1, RV5, RV15). Features enter the HAR as ln(RV_k / k), i.e. log
per-minute variance rates, so all lags share a scale.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

GK_C = 2.0 * np.log(2.0) - 1.0
RATE_FLOOR = 1e-9  # per-minute variance floor (typical BTC ~4e-7)


def minute_variance(df: pd.DataFrame) -> np.ndarray:
    lo, hi = np.log(df["open"].values), np.log(df["high"].values)
    ll, lc = np.log(df["low"].values), np.log(df["close"].values)
    gk = 0.5 * (hi - ll) ** 2 - GK_C * (lc - lo) ** 2
    gap = np.zeros_like(lo)
    gap[1:] = (lo[1:] - lc[:-1]) ** 2
    return np.clip(gk, 0.0, None) + gap


def cumsum0(x: np.ndarray) -> np.ndarray:
    """C with C[0]=0 and C[i+1]=sum(x[:i+1]); window sum over x[a:b] = C[b]-C[a]."""
    c = np.empty(len(x) + 1)
    c[0] = 0.0
    np.cumsum(x, out=c[1:])
    return c


def lag_lnrates(C: np.ndarray, end: np.ndarray, lags) -> dict[int, np.ndarray]:
    """ln per-minute rate over the `k` minutes ending at index `end` (inclusive)."""
    out = {}
    for k in lags:
        a = np.maximum(end + 1 - k, 0)
        n = (end + 1 - a).astype(float)
        s = C[end + 1] - C[a]
        out[k] = np.log(np.maximum(s / n, RATE_FLOOR))
    return out


def calendar_features(index: pd.DatetimeIndex, end: np.ndarray) -> dict[str, np.ndarray]:
    t = index[end]
    return {"hour": t.hour.values.astype(int), "weekend": (t.day_of_week.values >= 5).astype(float)}


def past_returns(close: np.ndarray, end: np.ndarray, ks=(1, 5, 15)) -> dict[int, np.ndarray]:
    lc = np.log(close)
    return {k: lc[end] - lc[np.maximum(end - k, 0)] for k in ks}


def settlement_proxy(df: pd.DataFrame) -> np.ndarray:
    """Average price of each minute (OHLC4): proxy for a 60-s TWAP ending at the minute's close."""
    return ((df["open"] + df["high"] + df["low"] + df["close"]) / 4.0).values
