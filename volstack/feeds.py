"""Live price feeds.

* BinanceFeed: public aggTrade stream (no account). Builds 1-minute OHLC bars
  for the HAR features and keeps the latest print as a fast spot.
* ChainlinkRTDS: Polymarket's legacy Real-Time Data Socket, topic
  `crypto_prices_chainlink` (btc/usd). The markets settle on Chainlink, so when
  this feed is up we use it for S, K and the settlement TWAP. Polymarket is
  migrating RTDS to "PolyBolt" (auth required, Pyth source); if the legacy
  socket stops answering we fall back to Binance and flag K as approximate.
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


class ChainlinkRTDS:
    def __init__(self, symbol: str = "btc/usd", keep_s: int = 3600):
        self.symbol = symbol
        self.hist: deque = deque(maxlen=keep_s * 2)  # (ts, price)
        self.price: float | None = None
        self.ts: float = 0.0
        self.connected = False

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

    def _ingest(self, payload):
        items = payload.get("data") if isinstance(payload.get("data"), list) else [payload]
        for it in items:
            v = it.get("value")
            if v is None:
                continue
            ts = float(it.get("timestamp", time.time() * 1000)) / 1000.0
            if not self.hist or ts > self.hist[-1][0]:
                self.hist.append((ts, float(v)))
                self.price, self.ts = float(v), ts

    async def run(self):
        import websockets

        sub = {"action": "subscribe", "subscriptions": [{
            "topic": "crypto_prices_chainlink", "type": "*",
            "filters": json.dumps({"symbol": self.symbol})}]}
        while True:
            try:
                async with websockets.connect(RTDS_WS, ping_interval=None) as ws:
                    await ws.send(json.dumps(sub))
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
                            if d.get("topic") == "crypto_prices_chainlink" and d.get("payload"):
                                if d["payload"].get("symbol", self.symbol) == self.symbol:
                                    self._ingest(d["payload"])
                    finally:
                        hb.cancel()
            except Exception as e:  # noqa: BLE001
                self.connected = False
                print(f"[chainlink-rtds] {type(e).__name__}: {e}; retry in 10s")
                await asyncio.sleep(10)
