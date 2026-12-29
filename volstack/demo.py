"""Demo mode: the live dashboard fed with synthetic data. No network, no real prices.

    python -m volstack demo --open              # same panel, made-up markets, on :8766
    python -m volstack demo --speed 10 --open   # 15-min windows last 90 s (see settlements fast)

Meant for working on the panel (dashboard.html) anywhere, including machines
that must not or cannot reach Polymarket. It reuses PaperTrader's websocket
server, snapshot/delta protocol, account and logs, so whatever renders here
renders the same with live data. Nothing here is a result.
"""
from __future__ import annotations

import asyncio
import contextlib
import math
import random
import tempfile
import time
from collections import deque

from .paper import SERIES_EVERY_S, TICK_S, MarketRunner, PaperTrader, _r
from .polymarket import WINDOW_S
from .strategy import Fill, Position, StrategyConfig

# (spot, vol per sqrt-second): BTC ~0.3 % over a 15-min window, alts a bit more
SPOT = {"btc": (59500.0, 0.00010), "eth": (1660.0, 0.00013), "sol": (71.4, 0.00016), "xrp": (0.945, 0.00015),
        "doge": (0.057, 0.00018), "bnb": (590.0, 0.00011), "hype": (63.6, 0.00020)}
FEE = {"btc": 0.05}


def _phi(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


class DemoRunner(MarketRunner):
    def __init__(self, eng, asset, window, speed: float, rng: random.Random):
        super().__init__(eng, asset, window, model=None, model_name="propio" if asset != "btc" else "BTC")
        self.rng = rng
        self.Wd = WINDOW_S[window] / speed
        s0, vol = SPOT.get(asset, (100.0, 0.00015))
        self.S = s0 * (1 + rng.uniform(-0.002, 0.002))
        self.speed = speed
        self.vol = vol * math.sqrt(speed)     # per sqrt(second) of demo time
        self.fee = FEE.get(asset, 0.01)
        self.noise = 0.0
        self._trades: deque = deque(maxlen=200)
        self.n = 0

    def trades(self, since: float = 0.0, limit: int = 40) -> list:
        return [t for t in self._trades if t[0] > since][-limit:]

    def _book(self, mid: float):
        r = self.rng
        tick = 0.01
        a0 = min(0.99, max(0.01, math.ceil((mid + 0.004) / tick) * tick))
        b0 = min(a0 - tick, max(0.01, math.floor((mid - 0.004) / tick) * tick))
        asks = [(round(a0 + i * tick, 2), round(r.uniform(40, 2200), 1)) for i in range(8) if a0 + i * tick < 1]
        bids = [(round(b0 - i * tick, 2), round(r.uniform(40, 2200), 1)) for i in range(8) if b0 - i * tick > 0]
        return asks, bids

    def demo_step(self, now: float):
        eng, r = self.eng, self.rng
        start = math.floor(now / self.Wd) * self.Wd
        if start != self.cur_start:
            self._roll_demo(start)
        end = start + self.Wd
        tau = end - now
        self.S *= math.exp(self.vol * math.sqrt(TICK_S) * r.gauss(0, 1))
        sig = self.vol * math.sqrt(max(tau, 1.0))
        p = _phi(math.log(self.S / self.K) / sig) if sig > 0 else float(self.S >= self.K)
        p = min(0.995, max(0.005, p))
        self.noise = 0.97 * self.noise + 0.03 * r.gauss(0, 0.25)  # ~3c of mispricing so the demo buys now and then
        mid = min(0.99, max(0.01, p + self.noise))
        ua, ub = self._book(mid)
        da, db = self._book(1 - mid)
        fee = lambda x: self.fee * x * (1 - x)  # noqa: E731
        eu = p - (ua[0][0] + fee(ua[0][0])) if ua else None
        ed = (1 - p) - (da[0][0] + fee(da[0][0])) if da else None
        if r.random() < 0.6:  # market prints
            side = "UP" if r.random() < 0.5 else "DOWN"
            px = (ua or [(mid, 0)])[0][0] if side == "UP" else (da or [(1 - mid, 0)])[0][0]
            self._trades.append([round(now, 3), side, px, round(r.expovariate(1 / 40), 2), "BUY"])
        cfg = self.cfg
        best = max(((eu or -1), "UP", ua), ((ed or -1), "DOWN", da), key=lambda x: x[0])
        if 5 < tau < self.Wd - 5 and best[0] >= cfg.min_edge and best[2] and r.random() < 0.08:
            price = best[2][0][0]
            shares = min(best[2][0][1], max(5.0, cfg.max_trade_usd * r.uniform(0.2, 1) / price))
            if self.pos.spent + shares * price < cfg.max_market_usd and eng.account.cash > shares * price:
                f = fee(price) * shares
                fill = Fill(best[1], shares, price, f, shares * price + f, "value",
                            p if best[1] == "UP" else 1 - p, best[0])
                self.pos.apply(fill)
                eng.account.buy(fill.cost)
                e, n = self.fill_edges.get(self.slug, (0.0, 0))
                self.fill_edges[self.slug] = (e + fill.edge * fill.shares, n + 1)
                eng.on_fill(self, self._mkt, fill, tau, now)
        if now - self._last_series >= SERIES_EVERY_S:
            self._last_series = now
            self.series.append([round(now, 2), _r(self.S, 2 if self.S > 100 else 6), round(p, 4), _r(mid), _r(eu), _r(ed)])
        digits = 2 if self.S > 100 else 5

        def rv(k):  # realised vol per minute over the last k (accelerated) minutes sampled in this window
            pts = [x for x in self.series if x[0] >= now - k * 60.0 / self.speed]
            if len(pts) < 3:
                return None
            ss = sum(math.log(b[1] / a[1]) ** 2 for a, b in zip(pts, pts[1:]))
            return round(math.sqrt(ss / max(pts[-1][0] - pts[0][0], 1e-9) * 60.0), 7)

        self.state = {
            "key": self.key, "asset": self.asset.upper(), "window": self.window, "status": "operando",
            "tradeable": True, "slug": self.slug, "question": f"{self.asset.upper()} Up or Down · DEMO {self.n}",
            "start": start, "end": end, "tau": round(tau, 2), "S": _r(self.S, digits), "K": _r(self.K, digits),
            "s_src": "binance-ajustado", "k_src": "polymarket", "basis": None, "p_up": round(p, 4),
            "ask_up": ua[0][0] if ua else None, "bid_up": ub[0][0] if ub else None,
            "ask_dn": da[0][0] if da else None, "bid_dn": db[0][0] if db else None,
            "edge_up": _r(eu), "edge_dn": _r(ed), "fee_rate": self.fee, "books": "ws",
            "liquid": True, "mid_up": _r(mid), "spread": _r(ua[0][0] - ub[0][0]) if ua and ub else None,
            "min_edge": cfg.min_edge, "model": self.model_name,
            "band": [cfg.min_price, cfg.max_price], "tau_window": [cfg.min_tau_s, cfg.max_tau_s],
            # same shape as the engine's model view; here a normal with made-up HAR weights
            "sig": round(sig, 7), "nu": None, "c": 1.0,
            "har": {"lags": [1, 5, 15], "rv": [rv(1), rv(5), rv(15)], "w": [0.35, 0.40, 0.25],
                    "fc": round(self.vol * math.sqrt(60.0), 7)},
        }
        pos = self.pos
        self.pos_state = {
            "up": _r(pos.up, 2), "up_avg": _r(pos.avg("UP")), "dn": _r(pos.dn, 2), "dn_avg": _r(pos.avg("DOWN")),
            "spent": _r(pos.spent, 2), "matched": _r(pos.matched, 2),
            "pnl_if_up": _r(pos.pnl(True), 2), "pnl_if_down": _r(pos.pnl(False), 2),
            "value": _r(pos.up * mid + pos.dn * (1 - mid) - pos.spent, 2),
        }
        self.ladder = {"up": {"asks": ua, "bids": ub}, "dn": {"asks": da, "bids": db}}

    def _roll_demo(self, start):
        eng = self.eng
        if self.cur_start is not None and self.pos is not None and self.pos.spent > 0:
            up_won = self.S >= self.K
            payout = self.pos.up if up_won else self.pos.dn
            e, n = self.fill_edges.pop(self.slug, (0.0, 0))
            pnl = eng.account.settle(self.slug, self.pos.spent, payout, up_won, e, "demo", n,
                                     equity=eng.account.cash + payout, market=self.key)
            eng.say(f"[{self.key}] LIQUIDADO {self.slug}: {'UP' if up_won else 'DOWN'} (demo) P&L ${pnl:+,.2f}")
        self.n += 1
        self.cur_start, self.pos = start, Position()
        self.K = self.S
        self.k_src = "polymarket"
        self.slug = f"{self.asset}-updown-{self.window}-demo{self.n}"
        self._mkt = type("M", (), {"slug": self.slug})()
        self._archive()
        self.series.clear()
        self._trades.clear()
        self._last_series = 0.0
        eng.say(f"[{self.key}] nuevo mercado {self.slug} · comisión {self.fee:.0%}")


class DemoTrader(PaperTrader):
    mode = "demo"

    def __init__(self, markets, speed=1.0, port=8766, open_browser=False, balance=335_000.0, seed=None):
        cfg = StrategyConfig(min_edge=0.03, max_trade_usd=balance * 0.01, max_market_usd=balance * 0.03)
        # a made-up day is not worth keeping: its files go when it ends
        self._dir = tempfile.TemporaryDirectory(prefix="volstack_demo_", ignore_cleanup_errors=True)
        super().__init__(None, cfg, markets=markets, out_dir=self._dir.name, use_official=False, use_ws_books=False,
                         start_balance=balance, reset_balance=True, port=port, open_browser=open_browser)
        rng = random.Random(seed)
        self.runners = [DemoRunner(self, a, w, speed, rng) for a, w in self.markets]
        self._msgs = 0

    def feeds(self) -> dict:
        self._msgs += random.randint(600, 900)
        return {"binance": True, "official": True, "polymarket": True, "polymarket_error": None,
                "books_ws": True, "book_msgs": self._msgs}

    def demo_tick(self, now: float):
        for r in self.runners:
            r.demo_step(now)
        if now - self._last_eq >= 1.0:
            self._last_eq = now
            self.equity_hist.append([round(now, 1), round(self.equity(), 4)])

    async def run(self, duration_s: float | None = None):
        runner = await self._serve() if self.port else None
        self.say("MODO DEMO: datos inventados, nada de esto es real")
        t_end = None if duration_s is None else time.time() + duration_s
        while t_end is None or time.time() < t_end:
            await asyncio.sleep(TICK_S - (time.time() % TICK_S))
            self.demo_tick(time.time())
        if runner is not None:
            await runner.cleanup()

    def close(self):
        super().close()
        self._dir.cleanup()


def run_demo(markets, speed=1.0, port=8766, open_browser=False, duration_s=None):
    t = DemoTrader(markets, speed=speed, port=port, open_browser=open_browser)
    with contextlib.closing(t), contextlib.suppress(KeyboardInterrupt):
        asyncio.run(t.run(duration_s))
