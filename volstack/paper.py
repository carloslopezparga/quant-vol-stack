"""Simulator (paper trading): live data, fake money, simulated fills. No order is ever sent.

Every second:
  1. spot S (Chainlink via RTDS when available, else Binance) and price to beat K
  2. HAR features from completed 1-min bars -> variance to settlement
  3. Student-t p_Up (TWAP-aware in the last minute)
  4. read both order books, run strategy.decide/execute on them
  5. log; after the close, settle against Polymarket's resolution (fallback: own TWAP)

The virtual account lives in runs/account.json and carries over between runs
(--reset-balance starts again). A live dashboard is served on http://127.0.0.1:8765.

Fills are simulated against the book we just read (optimistic: no latency, no
queue). Use `replay` with latency to stress that.
"""
from __future__ import annotations

import asyncio
import csv
import gzip
import json
import time
from collections import deque
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from .account import Account
from .data import fetch_binance_recent
from .feeds import BinanceFeed, ChainlinkRTDS
from .features import minute_variance
from .fees import all_in_cost
from .model import VolStackModel
from .polymarket import WINDOW_S, fetch_book, fetch_market, fetch_resolution, window_start
from .pricing import twap_expected_log
from .strategy import Position, StrategyConfig, decide, execute

DASHBOARD_HTML = Path(__file__).with_name("dashboard.html")


class CsvLog:
    def __init__(self, path: Path, fields: list[str]):
        self.path, self.fields = path, fields
        new = not path.exists()
        self.f = open(path, "a", newline="")
        self.w = csv.DictWriter(self.f, fieldnames=fields, extrasaction="ignore")
        if new:
            self.w.writeheader()

    def write(self, row: dict):
        self.w.writerow(row)
        self.f.flush()


def _r(x, n=4):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), n)


class PaperTrader:
    def __init__(self, model: VolStackModel, cfg: StrategyConfig, asset="btc", window="15m",
                 out_dir="runs", record=False, use_chainlink=True, start_balance=1000.0,
                 reset_balance=False, port: int | None = 8765, open_browser=False):
        self.model, self.cfg, self.asset, self.window = model, cfg, asset, window
        self.W = WINDOW_S[window]
        self.port, self.open_browser = port, open_browser
        self.out = Path(out_dir) / time.strftime("paper_%Y%m%d_%H%M%S")
        self.out.mkdir(parents=True, exist_ok=True)
        self.account = Account.load_or_new(Path(out_dir) / "account.json", start_balance, reset_balance)
        self.binance = BinanceFeed(symbol=f"{asset}usdt")
        self.chainlink = ChainlinkRTDS(symbol=f"{asset}/usd") if use_chainlink else None
        self.record = gzip.open(self.out / "books.jsonl.gz", "at") if record else None
        self.ticks = CsvLog(self.out / "ticks.csv", ["ts", "slug", "tau_s", "S", "K", "src", "p_up",
                                                     "ask_up", "ask_dn", "edge_up", "edge_dn"])
        self.fills = CsvLog(self.out / "fills.csv", ["ts", "slug", "side", "shares", "avg_price", "fee",
                                                     "cost", "reason", "model_value", "edge", "tau_s"])
        self.settles = CsvLog(self.out / "settlements.csv", ["slug", "K", "up_won", "source", "up", "dn",
                                                             "spent", "pnl", "cash"])
        self.hist_bars: pd.DataFrame | None = None
        self._feat_cache = (None, None)
        self._twap_samples: list = []
        self._consumed: dict = {}  # token -> {price: shares we (virtually) took}
        self._seen: dict = {}      # token -> {price: level size when we took}
        self.pending: dict = {}    # slug -> {"pos": Position, "est": payout estimate or None}
        self._pos: Position | None = None
        # dashboard state
        self.started = time.time()
        self.poly_ok, self.poly_err = None, None
        self.market_state: dict = {}
        self.pos_state: dict = {}
        self.price_hist: deque = deque(maxlen=1500)
        self.prob_hist: list = []
        self.fill_log: deque = deque(maxlen=60)
        self.log: deque = deque(maxlen=80)
        self.fill_edges: dict = {}  # slug -> (sum edge*shares, n fills)
        with open(self.out / "config.json", "w") as f:
            json.dump({"cfg": asdict(cfg), "asset": asset, "window": window}, f, indent=1)

    # ------------------------------------------------------------ helpers
    def _say(self, msg: str):
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        self.log.append(line)
        print(line, flush=True)

    def _bars_df(self) -> pd.DataFrame:
        live = pd.DataFrame(list(self.binance.bars), columns=["t", "open", "high", "low", "close", "volume"])
        if len(live):
            live.index = pd.to_datetime(live.pop("t"), unit="s", utc=True)
            df = pd.concat([self.hist_bars, live])
            df = df[~df.index.duplicated(keep="last")].sort_index()
        else:
            df = self.hist_bars
        return df

    def _features(self):
        df = self._bars_df()
        key = df.index[-1]
        if self._feat_cache[0] != key:
            m = minute_variance(df)
            X = self.model.har.features_at(m, df.index, np.array([len(df) - 1]))
            self._feat_cache = (key, (X, df))
        return self._feat_cache[1]

    def _spot(self, now):
        cl = self.chainlink
        if cl is not None and cl.price is not None and now - cl.ts < 5:
            return cl.price, "chainlink"
        return self.binance.price, "binance"

    def _price_to_beat(self, start, df):
        cl = self.chainlink
        if cl is not None and cl.hist and cl.hist[0][0] <= start:
            p = cl.price_at(start)
            if p is not None:
                return p, "chainlink"
        t = pd.Timestamp(start, unit="s", tz="UTC")
        if t in df.index:
            return float(df.loc[t, "open"]), "binance_aprox"
        return None, None

    def _refresh_consumed(self, token, book):
        """Our paper fills don't touch the real book. Keep treating liquidity we
        took as gone until that price level changes size (someone traded/requoted)."""
        used, seen = self._consumed.setdefault(token, {}), self._seen.setdefault(token, {})
        sizes = dict(book.asks)
        for price in list(used):
            if sizes.get(price) != seen.get(price):
                used.pop(price, None)
        self._seen[token] = sizes

    def _open_value(self, pos: Position | None, p: float | None) -> float:
        v = 0.0
        if pos is not None and p is not None:
            v += pos.up * p + pos.dn * (1 - p)
        for item in self.pending.values():
            v += item["est"] if item["est"] is not None else item["pos"].spent
        return v

    # ------------------------------------------------------------ dashboard
    def snapshot(self) -> dict:
        p = self.market_state.get("p_up")
        stats = self.account.stats(self._open_value(self._pos, p))
        return {
            "now": time.time(), "started": self.started, "asset": self.asset.upper(), "window": self.window,
            "feeds": {"binance": self.binance.connected and self.binance.price is not None,
                      "chainlink": None if self.chainlink is None else bool(self.chainlink.connected and self.chainlink.price),
                      "polymarket": self.poly_ok, "polymarket_error": self.poly_err},
            "cfg": {"min_edge": self.cfg.min_edge, "fee_rate": self.cfg.fee_rate,
                    "max_trade": self.cfg.max_trade_usd, "max_market": self.cfg.max_market_usd,
                    "pair_lock": self.cfg.pair_lock, "kelly": self.cfg.kelly_fraction},
            "account": {k: _r(v) if isinstance(v, float) else v for k, v in stats.items()},
            "market": self.market_state, "position": self.pos_state,
            "pending": [{"slug": k, "spent": _r(v["pos"].spent, 2)} for k, v in self.pending.items()],
            "series": {"price": list(self.price_hist)[-900:], "prob": self.prob_hist[-900:]},
            "equity_curve": self.account.equity_curve[-500:],
            "fills": list(self.fill_log)[::-1][:40],
            "settlements": self.account.settled[::-1][:30],
            "log": list(self.log)[::-1][:60],
        }

    async def _serve(self):
        from aiohttp import web

        async def index(_):
            return web.Response(text=DASHBOARD_HTML.read_text(encoding="utf-8"), content_type="text/html")

        async def state(_):
            return web.json_response(self.snapshot(), dumps=lambda o: json.dumps(o, default=str))

        app = web.Application()
        app.router.add_get("/", index)
        app.router.add_get("/api/state", state)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", self.port).start()
        url = f"http://127.0.0.1:{self.port}"
        self._say(f"panel en {url}")
        if self.open_browser:
            import webbrowser
            webbrowser.open(url)
        return runner

    # ---------------------------------------------------------------- run
    async def run(self, duration_s: float | None = None):
        import aiohttp

        runner = await self._serve() if self.port else None
        self._say(f"calentando con velas de Binance ... carpeta {self.out}")
        self.hist_bars = await asyncio.to_thread(fetch_binance_recent, 1500, f"{self.asset.upper()}USDT")
        tasks = [asyncio.create_task(self.binance.run())]
        if self.chainlink is not None:
            tasks.append(asyncio.create_task(self.chainlink.run()))
        t_end = None if duration_s is None else time.time() + duration_s
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            cur_start, market, pos, K, k_src = None, None, None, None, None
            last_tick = 0.0
            while t_end is None or time.time() < t_end:
                await asyncio.sleep(1.0 - (time.time() % 1.0))
                now = time.time()
                if self.binance.price is None:
                    continue
                start = window_start(now, self.window)
                if start != cur_start:
                    if market is not None and pos is not None and pos.spent > 0:
                        self.pending[market.slug] = {"pos": pos, "est": None}
                        asyncio.create_task(self._settle(session, market, pos, K))
                    cur_start, pos, K, market = start, Position(), None, None
                    self._pos = pos
                    self._twap_samples, self.prob_hist = [], []
                    self.market_state, self.pos_state = {}, {}
                if market is None:
                    try:
                        market = await fetch_market(session, self.asset, self.window, start)
                        self.poly_ok = market is not None
                        self.poly_err = None if market else "el mercado de esta ventana aún no aparece"
                    except Exception as e:  # noqa: BLE001
                        market = None
                        err = f"{type(e).__name__}: {e}"
                        if err != self.poly_err:
                            self._say(f"no llego a la API de Polymarket ({err})")
                        self.poly_ok, self.poly_err = False, err
                    if market is None:
                        continue
                    if market.fees_enabled:
                        self.cfg.fee_rate, self.cfg.fee_exponent = market.fee_rate, market.fee_exponent
                    self._say(f"nuevo mercado {market.slug}")
                X, df = self._features()
                if K is None:
                    K, k_src = self._price_to_beat(start, df)
                    if K is None:
                        continue
                S, src = self._spot(now)
                self.price_hist.append([round(now, 1), round(S, 2)])
                tau_s = market.end_ts - now
                center = None
                if tau_s < self.model.twap_s:
                    self._twap_samples.append(S)
                    center = twap_expected_log(S, tau_s, self.model.twap_s, np.mean(self._twap_samples))
                p = float(self.model.prob_up(np.array([S]), np.array([K]), X, np.array([tau_s]),
                                             log_center=center)[0])
                try:
                    bu, bd = await asyncio.gather(fetch_book(session, market.up_token),
                                                  fetch_book(session, market.down_token))
                    self.poly_ok, self.poly_err = True, None
                except Exception as e:  # noqa: BLE001
                    self.poly_ok, self.poly_err = False, f"order book: {type(e).__name__}: {e}"
                    continue
                if self.record is not None:
                    self.record.write(json.dumps({"ts": now, "slug": market.slug, "S": S, "src": src, "K": K,
                                                  "up_asks": bu.asks[:10], "up_bids": bu.bids[:10],
                                                  "dn_asks": bd.asks[:10], "dn_bids": bd.bids[:10]}) + "\n")
                equity = self.account.cash + self._open_value(pos, p)
                self.cfg.bankroll = max(equity, 0.0)  # Kelly sizes on current (fake) equity
                for tok, bk in ((market.up_token, bu), (market.down_token, bd)):
                    self._refresh_consumed(tok, bk)
                for order in decide(p, bu, bd, pos, tau_s, now, self.cfg, cash=self.account.cash):
                    tok, bk = (market.up_token, bu) if order.side == "UP" else (market.down_token, bd)
                    fill = execute(order, bk, self.cfg, consumed=self._consumed.setdefault(tok, {}))
                    if fill is None:
                        continue
                    pos.apply(fill)
                    self.account.buy(fill.cost)
                    if order.reason == "value":
                        pos.last_value_ts = now
                    e, n = self.fill_edges.get(market.slug, (0.0, 0))
                    self.fill_edges[market.slug] = (e + fill.edge * fill.shares, n + 1)
                    row = {"ts": now, "slug": market.slug, "tau_s": round(tau_s, 1), **asdict(fill)}
                    self.fills.write(row)
                    self.fill_log.append({k: (_r(v) if isinstance(v, float) else v) for k, v in row.items()})
                    self._say(f"COMPRA {fill.side} {fill.shares:.1f} acc @ {fill.avg_price:.3f} "
                              f"coste ${fill.cost:.2f} edge {fill.edge:+.3f} ({fill.reason})")
                eu = p - all_in_cost(bu.best_ask, self.cfg.fee_rate, self.cfg.fee_exponent) if bu.best_ask else None
                ed = (1 - p) - all_in_cost(bd.best_ask, self.cfg.fee_rate, self.cfg.fee_exponent) if bd.best_ask else None
                mid_up = (bu.best_ask + bu.best_bid) / 2 if bu.best_ask and bu.best_bid else bu.best_ask
                self.prob_hist.append([round(now, 1), round(p, 4), _r(mid_up)])
                self.market_state = {
                    "slug": market.slug, "question": market.question, "start": market.start_ts,
                    "end": market.end_ts, "tau": round(tau_s, 1), "S": _r(S, 2), "K": _r(K, 2),
                    "s_src": src, "k_src": k_src, "p_up": round(p, 4),
                    "ask_up": bu.best_ask, "bid_up": bu.best_bid, "ask_dn": bd.best_ask, "bid_dn": bd.best_bid,
                    "edge_up": _r(eu), "edge_dn": _r(ed),
                    "depth_up": _r(sum(s for _, s in bu.asks[:5]), 1), "depth_dn": _r(sum(s for _, s in bd.asks[:5]), 1),
                    "fee_rate": self.cfg.fee_rate,
                }
                self.pos_state = {
                    "up": _r(pos.up, 2), "up_avg": _r(pos.avg("UP")), "dn": _r(pos.dn, 2), "dn_avg": _r(pos.avg("DOWN")),
                    "spent": _r(pos.spent, 2), "matched": _r(pos.matched, 2),
                    "pnl_if_up": _r(pos.pnl(True), 2), "pnl_if_down": _r(pos.pnl(False), 2),
                    "value": _r(pos.up * p + pos.dn * (1 - p) - pos.spent, 2),
                }
                if now - last_tick >= 5:
                    last_tick = now
                    self.ticks.write({"ts": now, "slug": market.slug, "tau_s": round(tau_s, 1), "S": S, "K": K,
                                      "src": f"{src}/{k_src}", "p_up": round(p, 4), "ask_up": bu.best_ask,
                                      "ask_dn": bd.best_ask, "edge_up": _r(eu), "edge_dn": _r(ed)})
        for t in tasks:
            t.cancel()
        if runner is not None:
            await runner.cleanup()

    async def _settle(self, session, market, pos: Position, K: float):
        end = market.end_ts
        await asyncio.sleep(max(0.0, end + 3 - time.time()))
        own, src = None, None
        if self.chainlink is not None:
            avg = self.chainlink.average(end - self.model.twap_s, end)
            if avg is not None:
                own, src = avg >= K, "estimación propia (Chainlink)"
        if own is None and self.binance.price is not None:
            own, src = self.binance.price >= K, "estimación propia (Binance)"
        if own is not None and market.slug in self.pending:
            self.pending[market.slug]["est"] = pos.up if own else pos.dn
        up_won = None
        for _ in range(60):  # Polymarket's resolution, up to ~10 min
            try:
                up_won = await fetch_resolution(session, market.slug)
            except Exception:  # noqa: BLE001
                up_won = None
            if up_won is not None:
                src = "Polymarket"
                break
            await asyncio.sleep(10)
        if up_won is None:
            up_won = bool(own)
        payout = pos.up if up_won else pos.dn
        e, n = self.fill_edges.pop(market.slug, (0.0, 0))
        pnl = self.account.settle(market.slug, pos.spent, payout, up_won, e, src, n)
        self.pending.pop(market.slug, None)
        self.settles.write({"slug": market.slug, "K": K, "up_won": up_won, "source": src, "up": round(pos.up, 2),
                            "dn": round(pos.dn, 2), "spent": round(pos.spent, 2), "pnl": round(pnl, 2),
                            "cash": round(self.account.cash, 2)})
        self._say(f"LIQUIDADO {market.slug}: {'UP' if up_won else 'DOWN'} ({src}) "
                  f"P&L ${pnl:+.2f} · saldo ${self.account.cash:,.2f}")


def run_paper(model_path: str, cfg: StrategyConfig, duration_s: float | None = None, **kw):
    model = VolStackModel.load(model_path)
    trader = PaperTrader(model, cfg, **kw)
    try:
        asyncio.run(trader.run(duration_s))
    except KeyboardInterrupt:
        print("\nparado. El saldo ficticio queda guardado en", trader.account.path)
