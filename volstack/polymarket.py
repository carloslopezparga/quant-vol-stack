"""Read-only Polymarket access: market discovery (Gamma), order books (CLOB), resolution.

No keys, no signing, no order placement. Endpoints are public.

Slug convention for crypto Up/Down markets (5m/15m/4h):
    {asset}-updown-{window}-{window_start_unix}   e.g. btc-updown-15m-1795756500
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from .fees import DEFAULT_EXPONENT, DEFAULT_RATE
from .strategy import Book

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
WINDOW_S = {"5m": 300, "15m": 900, "4h": 14400}


def window_start(ts: float, window: str) -> int:
    w = WINDOW_S[window]
    return int(ts // w * w)


def market_slug(asset: str, window: str, start: int) -> str:
    return f"{asset.lower()}-updown-{window}-{int(start)}"


def _maybe_json(x):
    if isinstance(x, str):
        try:
            return json.loads(x)
        except json.JSONDecodeError:
            return x
    return x


@dataclass
class MarketInfo:
    slug: str
    condition_id: str
    up_token: str
    down_token: str
    start_ts: int
    end_ts: int
    question: str = ""
    fee_rate: float = DEFAULT_RATE
    fee_exponent: float = DEFAULT_EXPONENT
    fees_enabled: bool = True


def parse_market(m: dict, slug: str, window: str) -> MarketInfo:
    outcomes = [str(o).lower() for o in _maybe_json(m.get("outcomes", '["Up","Down"]'))]
    tokens = [str(t) for t in _maybe_json(m.get("clobTokenIds", "[]"))]
    up_i = outcomes.index("up") if "up" in outcomes else 0
    dn_i = 1 - up_i
    start = int(slug.rsplit("-", 1)[-1])
    fs = _maybe_json(m.get("feeSchedule")) or {}
    rate = float(fs.get("rate", DEFAULT_RATE)) if isinstance(fs, dict) else DEFAULT_RATE
    expo = float(fs.get("exponent", DEFAULT_EXPONENT)) if isinstance(fs, dict) else DEFAULT_EXPONENT
    return MarketInfo(
        slug=slug, condition_id=m.get("conditionId", ""), up_token=tokens[up_i],
        down_token=tokens[dn_i], start_ts=start, end_ts=start + WINDOW_S[window],
        question=m.get("question", ""), fee_rate=rate, fee_exponent=expo,
        fees_enabled=bool(m.get("feesEnabled", True)),
    )


async def fetch_market(session, asset: str, window: str, start: int) -> MarketInfo | None:
    slug = market_slug(asset, window, start)
    async with session.get(f"{GAMMA}/markets/slug/{slug}") as r:
        if r.status != 200:
            return None
        m = await r.json()
    if isinstance(m, list):
        m = m[0] if m else None
    return parse_market(m, slug, window) if m else None


async def fetch_book(session, token_id: str) -> Book:
    async with session.get(f"{CLOB}/book", params={"token_id": token_id}) as r:
        r.raise_for_status()
        b = await r.json()
    ts = float(b.get("timestamp", 0)) / 1000.0
    return Book.from_levels([(l["price"], l["size"]) for l in b.get("asks", [])],
                            [(l["price"], l["size"]) for l in b.get("bids", [])], ts)


async def fetch_resolution(session, slug: str) -> bool | None:
    """True if Up won, False if Down won, None if not resolved yet."""
    async with session.get(f"{GAMMA}/markets/slug/{slug}") as r:
        if r.status != 200:
            return None
        m = await r.json()
    if isinstance(m, list):
        m = m[0] if m else {}
    prices = [float(p) for p in _maybe_json(m.get("outcomePrices", "[]")) or []]
    outcomes = [str(o).lower() for o in _maybe_json(m.get("outcomes", "[]")) or []]
    if not prices or "up" not in outcomes or not m.get("closed"):
        return None
    p_up = prices[outcomes.index("up")]
    if p_up >= 0.99:
        return True
    if p_up <= 0.01:
        return False
    return None
