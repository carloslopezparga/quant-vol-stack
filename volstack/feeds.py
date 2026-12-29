"""Live prices, all of them public and without an account.

* BinanceFeed: the trades and the best bid and ask of Binance. Builds the 1-minute candles of the
  HAR features and keeps the middle of the book, which is there also when nobody trades.
* OfficialPrice: the markets settle on a 60-second average of Chainlink, in dollars. Polymarket gave
  that price live until 30 November 2026; what replaces it asks for an account and for a key of
  Chainlink, and this program has neither. The price of every 5-minute boundary is still public, a
  couple of minutes later. With it we learn how far Binance (in USDT) is from it, and take that off.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import math
import time
from collections import deque

BINANCE_WS = [
    "wss://data-stream.binance.vision/stream?streams={sym}@aggTrade/{sym}@bookTicker",
    "wss://stream.binance.com:9443/stream?streams={sym}@aggTrade/{sym}@bookTicker",
]
SILENCE_S = 20.0   # a socket that says nothing for this long is dead (the computer slept, the wifi changed)
RETRY_S = 2.0
BOUNDARY_S = 300   # every window, of 5 or of 15 minutes, starts and ends on one of these
AVERAGE_S = 60.0   # Polymarket's price at a boundary is the average of the minute before it
LAG_S = 3.0        # and Chainlink comes this much behind Binance (scripts/gap_study.py)


async def keep_awake(ws, every_s: float):
    """The text PING that Polymarket's sockets want. It ends quietly with the connection: whoever
    is reading from it is the one that tells."""
    with contextlib.suppress(Exception):
        while True:
            await asyncio.sleep(every_s)
            await ws.send("PING")


async def hear(ws) -> str:
    """The next message of a socket that never stays quiet for long. If it does, it is given up."""
    try:
        return await asyncio.wait_for(ws.recv(), SILENCE_S)
    except TimeoutError:
        raise ConnectionError(f"nothing heard for {SILENCE_S:.0f} s") from None


class PriceSeries:
    """The last price of every second, for averages over a stretch of time."""

    def __init__(self, keep_s: int = 3600):
        self.hist: deque = deque(maxlen=keep_s)  # (time, price), ascending, one a second

    def ingest(self, ts: float, price: float):
        if self.hist and int(ts) <= int(self.hist[-1][0]):
            if int(ts) < int(self.hist[-1][0]):
                return
            self.hist.pop()
        self.hist.append((ts, price))

    def average(self, t0: float, t1: float, max_gap: float) -> float | None:
        """The mean over [t0, t1), each price for as long as it was the last one. None if we were not
        listening since before it starts, or were deaf for longer than `max_gap` at any point of it:
        half a minute is not the average of the minute."""
        pts = [x for x in self.hist if x[0] < t1]
        first = next((i for i in reversed(range(len(pts))) if pts[i][0] <= t0), None)
        if first is None:
            return None
        pts = pts[first:]
        ends = [*(t for t, _ in pts[1:]), t1]
        if max(end - t for (t, _), end in zip(pts, ends)) > max_gap:
            return None
        return sum(p * (end - max(t, t0)) for (t, p), end in zip(pts, ends)) / (t1 - t0)


class BinanceFeed:
    def __init__(self, symbol: str = "btcusdt", max_bars: int = 2000):
        self.symbol = symbol
        self.price: float | None = None  # the middle of the book; the last trade until there is one
        self.ts: float = 0.0
        self.seconds = PriceSeries()
        self.bars: deque = deque(maxlen=max_bars)  # (minute_open_ts, o, h, l, c, v)
        self._cur = None
        self._whole = True      # the minute in progress has been heard from its first second
        self._joining = False   # connected, and no trade yet
        self._book = False      # and no book yet
        self.heard = 0          # trades on this connection...
        self.lag = 0.0          # ...and the smallest (our clock - trade time): the network, or a clock that is off
        self.connected = False

    def _join(self):
        """A connection opens in the middle of a minute: that candle, and the one we were hearing
        when the last connection fell, would be missing trades. Neither is kept (`PaperTrader`
        asks Binance for the minutes that are missing)."""
        self._whole, self._joining, self._book, self.heard = False, True, False, 0

    def _say(self, ts: float, p: float):
        self.price, self.ts = p, ts
        self.seconds.ingest(ts, p)

    def _on_book(self, bid: float, ask: float):
        """A quiet coin can go ten seconds without a trade, and its price does not wait for one."""
        if bid > 0 and ask > 0:
            self._book = True
            self._say(time.time(), (bid + ask) / 2)

    def _on_trade(self, ts: float, p: float, q: float):
        if not self._book:
            self._say(ts, p)
        late = time.time() - ts
        self.lag = min(self.lag, late) if self.heard else late
        self.heard += 1
        minute = int(ts // 60 * 60)
        if self._cur is None or minute > self._cur[0]:
            if self._cur is not None and self._whole:
                self.bars.append(tuple(self._cur))
            self._cur = [minute, p, p, p, p, q]
            self._whole = not self._joining
        else:
            c = self._cur
            c[2], c[3], c[4], c[5] = max(c[2], p), min(c[3], p), p, c[5] + q
        self._joining = False

    async def run(self):
        import websockets

        i = 0
        while True:
            url = BINANCE_WS[i % len(BINANCE_WS)].format(sym=self.symbol)
            try:
                async with websockets.connect(url, ping_interval=20) as ws:
                    self._join()
                    self.connected = True
                    async for msg in ws:
                        d = json.loads(msg)
                        d = d.get("data", d)
                        if "T" in d:
                            self._on_trade(d["T"] / 1000.0, float(d["p"]), float(d["q"]))
                        elif "b" in d:
                            self._on_book(float(d["b"]), float(d["a"]))
            except Exception as e:  # noqa: BLE001
                print(f"[binance] {type(e).__name__}: {e}; reconnecting")
                i += 1
            self.connected = False
            await asyncio.sleep(RETRY_S)  # also after a clean close (Binance hangs up once a day)


class OfficialPrice:
    """The price of the markets, worked out from Binance.

    Binance quotes in USDT, which is worth a little less than a dollar, and Chainlink averages many
    exchanges. The gap between the two moves slowly, so the last boundaries say how much it is now,
    and `miss` how far this has been from the next one.
    """

    SMOOTH = 0.5          # how much each new boundary counts (scripts/gap_study.py)
    KEEP = 48             # boundaries that are remembered: four hours
    MAX_OLD_S = 3600.0    # without an official price for this long, the gap is not known any more

    def __init__(self):
        self.at: dict[int, float] = {}     # boundary -> what Polymarket says
        self._ours: dict[int, float] = {}  # boundary -> what Binance said over the same minute
        self.gap: float | None = None      # ln(Binance / official)
        self.miss: float | None = None     # typical error of the next one, also in log

    def learn(self, boundary: int, official: float, ours: float | None):
        self.at[boundary] = official
        if ours is not None:
            self._ours[boundary] = ours
        for old in sorted(self.at)[:-self.KEEP]:
            self.at.pop(old)
            self._ours.pop(old, None)
        self.gap, misses = None, []
        for t in sorted(self._ours):
            x = math.log(self._ours[t] / self.at[t])
            if self.gap is not None:
                misses.append(x - self.gap)
            self.gap = x if self.gap is None else self.gap + self.SMOOTH * (x - self.gap)
        self.miss = math.sqrt(sum(m * m for m in misses) / len(misses)) if len(misses) > 2 else None

    def known(self, now: float) -> bool:
        return self.gap is not None and now - max(self._ours) <= self.MAX_OLD_S

    def estimate(self, binance: float) -> float:
        return binance * math.exp(-self.gap)
