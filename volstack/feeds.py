"""Live price feeds.

* BinanceFeed: public aggTrade stream (no account). Builds 1-minute OHLC bars
  for the HAR features and keeps the latest print as a fast spot.
* ChainlinkHub: Polymarket's Real-Time Data Socket, topic
  `crypto_prices_chainlink` (btc/usd, eth/usd, ...). The markets settle on
  Chainlink, so it is the source for S, K and the settlement. Binance prints
  sit ~$40-70 above Chainlink BTC/USD (USDT basis), so the two are never mixed
  in one S - K: without fresh Chainlink the simulator shows prices but does
  not trade.
"""
from __future__ import annotations

import asyncio
import json
import time
from collections import deque

BINANCE_WS = [
    "wss://data-stream.binance.vision/ws/{sym}@aggTrade",
    "wss://stream.binance.com:9443/ws/{sym}@aggTrade",
]
RTDS_WS = "wss://ws-live-data.polymarket.com"


class BinanceFeed:
    def __init__(self, symbol: str = "btcusdt", max_bars: int = 2000):
        self.symbol = symbol
        self.price: float | None = None
        self.ts: float = 0.0
        self.bars: deque = deque(maxlen=max_bars)  # (minute_open_ts, o, h, l, c, v)
        self._cur = None
        self.connected = False

    def _on_trade(self, ts: float, p: float, q: float):
        self.price, self.ts = p, ts
        minute = int(ts // 60 * 60)
        if self._cur is None or minute > self._cur[0]:
            if self._cur is not None:
                self.bars.append(tuple(self._cur))
            self._cur = [minute, p, p, p, p, q]
        else:
            c = self._cur
            c[2], c[3], c[4], c[5] = max(c[2], p), min(c[3], p), p, c[5] + q

    async def run(self):
        import websockets

        i = 0
        while True:
            url = BINANCE_WS[i % len(BINANCE_WS)].format(sym=self.symbol)
            try:
                async with websockets.connect(url, ping_interval=20) as ws:
                    self.connected = True
                    async for msg in ws:
                        d = json.loads(msg)
                        self._on_trade(d["T"] / 1000.0, float(d["p"]), float(d["q"]))
            except Exception as e:  # noqa: BLE001
                self.connected = False
                print(f"[binance] {type(e).__name__}: {e}; reconnecting")
                i += 1
                await asyncio.sleep(2)


class ChainlinkSeries:
    """Chainlink prices of one symbol (e.g. "btc/usd"), fed by ChainlinkHub."""

    def __init__(self, symbol: str, keep_s: int = 3600, hub: "ChainlinkHub | None" = None):
        self.symbol = symbol
        self.hist: deque = deque(maxlen=keep_s * 2)  # (ts, price), ascending
        self.price: float | None = None
        self.ts: float = 0.0
        self._hub = hub

    @property
    def connected(self) -> bool:
        return bool(self._hub and self._hub.connected)

    def fresh(self, now: float, max_age: float = 5.0) -> bool:
        return self.price is not None and now - self.ts < max_age

    def covers(self, t: float) -> bool:
        return bool(self.hist) and self.hist[0][0] <= t

    def price_at(self, t: float) -> float | None:
        """Last price with timestamp <= t (None if we have nothing that old)."""
        best = None
        for ts, p in self.hist:
            if ts <= t:
                best = p
            else:
                break
        return best

    def average(self, t0: float, t1: float) -> float | None:
        xs = [p for ts, p in self.hist if t0 <= ts <= t1]
        return sum(xs) / len(xs) if xs else None

    def ingest(self, ts: float, v: float):
        if not self.hist or ts > self.hist[-1][0]:
            self.hist.append((ts, v))
            self.price, self.ts = v, ts
        elif not any(t == ts for t, _ in self.hist):
            # backfill from the connection snapshot: older points, merge in order
            pts = sorted([*self.hist, (ts, v)])
            self.hist.clear()
            self.hist.extend(pts)


class ChainlinkHub:
    """Polymarket's Real-Time Data Socket, topic `crypto_prices_chainlink`.

    The markets settle on Chainlink. A subscription *with* a symbol filter only
    returns a ~60 s snapshot and then goes quiet, so we subscribe without a
    filter (all symbols stream ~1/s) and keep the ones we track. The filtered
    subscriptions are still sent once per connection to backfill that snapshot.
    """

    def __init__(self, symbols=("btc/usd",), keep_s: int = 3600):
        self.series = {s: ChainlinkSeries(s, keep_s, hub=self) for s in symbols}
        self.connected = False
        self.last_msg = 0.0

    def get(self, symbol: str) -> ChainlinkSeries:
        if symbol not in self.series:
            self.series[symbol] = ChainlinkSeries(symbol, hub=self)
        return self.series[symbol]

    def _ingest(self, payload: dict):
        sym = payload.get("symbol")
        ser = self.series.get(sym)
        if ser is None:
            return
        items = payload.get("data") if isinstance(payload.get("data"), list) else [payload]
        for it in items:
            v = it.get("value")
            if v is None:
                continue
            ts = float(it.get("timestamp", time.time() * 1000)) / 1000.0
            ser.ingest(ts, float(v))

    async def run(self):
        import websockets

        while True:
            subs = [{"topic": "crypto_prices_chainlink", "type": "*", "filters": ""}]
            subs += [{"topic": "crypto_prices_chainlink", "type": "*", "filters": json.dumps({"symbol": s})}
                     for s in self.series]
            try:
                async with websockets.connect(RTDS_WS, ping_interval=None, max_size=None) as ws:
                    await ws.send(json.dumps({"action": "subscribe", "subscriptions": subs}))
                    self.connected = True

                    async def heartbeat():
                        while True:
                            await asyncio.sleep(5)
                            await ws.send("PING")

                    hb = asyncio.create_task(heartbeat())
                    try:
                        async for msg in ws:
                            if not msg or msg[0] != "{":
                                continue
                            d = json.loads(msg)
                            if d.get("topic") in ("crypto_prices_chainlink", "crypto_prices") and d.get("payload"):
                                self.last_msg = time.time()
                                self._ingest(d["payload"])
                    finally:
                        hb.cancel()
            except Exception as e:  # noqa: BLE001
                print(f"[chainlink-rtds] {type(e).__name__}: {e}; retry in 5s")
            self.connected = False
            await asyncio.sleep(5)
