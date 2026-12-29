"""Read-only Polymarket access: market discovery (Gamma), order books (CLOB), resolution.

No keys, no signing, no order placement. Endpoints are public.

Slug convention for crypto Up/Down markets (5m/15m/4h):
    {asset}-updown-{window}-{window_start_unix}   e.g. btc-updown-15m-1795756500
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

from .feeds import RETRY_S, hear, keep_awake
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


def _own_address() -> tuple[str, int]:
    """Gamma's answers are kept for five minutes on the way, by address: asking again at the same one is
    getting the same answer. What is about to change is asked for at one of its own each time."""
    return "at", time.time_ns() // 10**6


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
    async with session.get(f"{GAMMA}/markets/slug/{slug}", params=[_own_address()]) as r:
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


async def fetch_official_prices(session, asset: str, boundaries: list[int]) -> dict[int, float]:
    """What Polymarket says the price was at each boundary: the `priceToBeat` of the window that starts
    there and the `finalPrice` of the one that ends there are the same number, whatever their length:
    a 60-second average of Chainlink. It is there some 25 s after the boundary."""
    slugs = {}
    for t in boundaries:
        for window in ("5m", "15m"):  # a coin can have one and not the other
            s = WINDOW_S[window]
            if t % s == 0:
                slugs[market_slug(asset, window, t)] = (t, "priceToBeat")
                slugs[market_slug(asset, window, t - s)] = (t, "finalPrice")
    params = [*(("slug", slug) for slug in slugs), ("limit", len(slugs)), _own_address()]
    async with session.get(f"{GAMMA}/events", params=params) as r:
        if r.status != 200:
            return {}
        events = await r.json()
    out = {}
    for e in events or []:
        if e.get("slug") in slugs:
            t, key = slugs[e["slug"]]
            v = (e.get("eventMetadata") or {}).get(key)
            if v:
                out[t] = float(v)
    return out


CLOB_WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"


class BookStream:
    """Live order books from the CLOB market websocket (read-only, no auth).

    `book` events are full snapshots, `price_change` events set the new size of
    one level (0 = gone), `last_trade_price` events are prints. Subscribing to a
    new set of tokens reconnects (markets roll every 5/15 min, so that is rare).
    """

    def __init__(self, keep_trades: int = 200):
        self.tokens: set[str] = set()
        self._asks: dict[str, dict[float, float]] = {}
        self._bids: dict[str, dict[float, float]] = {}
        self.updated: dict[str, float] = {}
        self.trades: dict[str, list] = {}
        self.keep_trades = keep_trades
        self.connected = False
        self.connected_at = 0.0   # when the current connection was opened
        self.last_msg = 0.0       # last message of any kind on the current connection
        self.msgs = 0
        self._changed = None

    def watch(self, tokens):
        new = {str(t) for t in tokens if t}
        if not new <= self.tokens:
            self.tokens |= new
            if self._changed is not None:
                self._changed.set()

    def forget(self, tokens):
        for t in tokens:
            self.tokens.discard(t)
            for d in (self._asks, self._bids, self.updated, self.trades):
                d.pop(t, None)

    def has(self, token: str) -> bool:
        return token in self.updated

    def fresh(self, token: str, now: float, max_silence_s: float = 5.0) -> bool:
        """The book can be traded on: we are connected, it has been refreshed on this connection
        (a reconnect leaves the old levels behind until the new snapshot) and the socket has not
        gone quiet (a half-open socket keeps the last book forever)."""
        return (self.connected and self.updated.get(token, 0.0) >= self.connected_at
                and now - self.last_msg <= max_silence_s)

    def book(self, token: str) -> Book | None:
        if token not in self.updated:
            return None
        return Book(asks=sorted(self._asks.get(token, {}).items()),
                    bids=sorted(self._bids.get(token, {}).items(), key=lambda x: -x[0]),
                    ts=self.updated[token])

    def _on(self, it: dict):
        et = it.get("event_type")
        now = time.time()
        if et == "book":
            tok = it.get("asset_id")
            self._asks[tok] = {float(l["price"]): float(l["size"]) for l in it.get("asks", []) if float(l["size"]) > 0}
            self._bids[tok] = {float(l["price"]): float(l["size"]) for l in it.get("bids", []) if float(l["size"]) > 0}
            self.updated[tok] = now
        elif et == "price_change":
            for ch in it.get("price_changes", []):
                tok = ch.get("asset_id")
                if tok not in self.updated:
                    continue
                side = self._bids if ch.get("side") == "BUY" else self._asks
                lv = side.setdefault(tok, {})
                p, s = float(ch["price"]), float(ch["size"])
                if s > 0:
                    lv[p] = s
                else:
                    lv.pop(p, None)
                self.updated[tok] = now
        elif et == "last_trade_price":
            tok = it.get("asset_id")
            tr = self.trades.setdefault(tok, [])
            tr.append((float(it.get("timestamp", now * 1000)) / 1000.0, float(it["price"]),
                       float(it.get("size", 0)), it.get("side", "")))
            del tr[:-self.keep_trades]

    async def run(self):
        import asyncio

        import websockets

        self._changed = asyncio.Event()
        while True:
            if not self.tokens:
                await self._changed.wait()
            self._changed.clear()
            subs = sorted(self.tokens)
            try:
                async with websockets.connect(CLOB_WS, ping_interval=None, max_size=None) as ws:
                    await ws.send(json.dumps({"assets_ids": subs, "type": "market"}))
                    self.connected_at = self.last_msg = time.time()
                    self.connected = True

                    async def reader():
                        while True:
                            msg = await hear(ws)
                            self.last_msg = time.time()  # PONG included: the socket is alive
                            if not msg or msg[0] not in "[{":
                                continue
                            d = json.loads(msg)
                            for it in (d if isinstance(d, list) else [d]):
                                self.msgs += 1
                                self._on(it)

                    hb = asyncio.create_task(keep_awake(ws, 8))
                    rd = asyncio.create_task(reader())
                    ch = asyncio.create_task(self._changed.wait())
                    try:
                        await asyncio.wait({rd, ch}, return_when=asyncio.FIRST_COMPLETED)
                    finally:      # also when the simulator ends: nobody is left reading from a closed socket
                        for t in (hb, rd, ch):
                            t.cancel()
                    if rd.done():
                        rd.result()     # what cut the connection
            except Exception as e:  # noqa: BLE001
                print(f"[clob-ws] {type(e).__name__}: {e}; reconnecting")
                await asyncio.sleep(RETRY_S)
            finally:
                self.connected = False
