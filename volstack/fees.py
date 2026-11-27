"""Polymarket taker fees.

Docs (Trading Fees, 2026): fee = C x feeRate x p x (1 - p), crypto feeRate = 0.07,
makers pay nothing. Each market also exposes `feeSchedule` {rate, exponent,
takerOnly, rebateRate}; we use rate * (p(1-p))**exponent so both the flat
formula (exponent=1) and older curved schedules can be expressed. Read the
live market's schedule instead of trusting these defaults.
"""
from __future__ import annotations

import numpy as np

DEFAULT_RATE = 0.07
DEFAULT_EXPONENT = 1.0


def taker_fee_per_share(price, rate: float = DEFAULT_RATE, exponent: float = DEFAULT_EXPONENT):
    p = np.asarray(price, dtype=float)
    return rate * (p * (1.0 - p)) ** exponent


def all_in_cost(price, rate: float = DEFAULT_RATE, exponent: float = DEFAULT_EXPONENT):
    """Price paid per share including the taker fee (USDC per share)."""
    return np.asarray(price, dtype=float) + taker_fee_per_share(price, rate, exponent)


def breakeven_prob(price, rate: float = DEFAULT_RATE, exponent: float = DEFAULT_EXPONENT):
    """Win probability needed for a taker buy at `price` to have zero expected value."""
    return all_in_cost(price, rate, exponent)
