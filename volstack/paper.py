"""Simulator (paper trading): live data, fake money, simulated fills. No order is ever sent.

Several markets run at once (e.g. btc-15m, btc-5m, eth-15m) on one shared fake
account. Four times a second, for each market:
  1. spot S and price to beat K, both Chainlink (what Polymarket settles on).
     If K could not be confirmed (joined mid-window and no official value yet),
     S and K both come from Binance so S - K stays consistent; Chainlink K with a
     stale Chainlink S uses Binance minus the measured Binance-Chainlink basis.
  2. HAR features from completed 1-min bars -> variance to settlement
  3. Student-t p_Up (TWAP-aware in the last minute)
  4. order books from the CLOB websocket (REST fallback), strategy.decide/execute
  5. after the close, settle against Polymarket's resolution (fallback: own TWAP)

Fills are simulated against the live book (optimistic: no latency, no queue).
Liquidity we take is treated as gone and comes back with a half-life, so a big
fake balance cannot take the same resting size over and over.

The virtual account lives in runs/account.json and carries over between runs
(--reset-balance starts again). A live dashboard is pushed over a websocket to
http://127.0.0.1:8765.
"""
from __future__ import annotations

import asyncio
import csv
import gzip
import json
import time
from collections import deque
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

from .account import Account
from .data import fetch_binance_recent
from .feeds import BinanceFeed, ChainlinkHub
from .features import minute_variance
from .fees import all_in_cost
from .model import VolStackModel
from .polymarket import (WINDOW_S, BookStream, fetch_book, fetch_market, fetch_price_to_beat,
                         fetch_resolution, market_slug, window_start)
from .pricing import twap_expected_log
from .strategy import Position, StrategyConfig, decide, execute

DASHBOARD_HTML = Path(__file__).with_name("dashboard.html")
DASHBOARD_GLASS = Path(__file__).with_name("dashboard_glass.html")  # the previous look, kept at /glass
SETTLED_SENT = 200     # settled markets sent to the panel (its statistics use them)
TICK_S = 0.25          # decision loop
PUSH_S = 0.25          # dashboard push
SERIES_EVERY_S = 0.5   # chart resolution
PAST_WINDOWS = 10      # finished windows kept per market for the panel's torus
PAST_POINTS = 110      # points kept of each one
K_TRUSTED = ("chainlink", "polymarket")
# Polymarket's priceToBeat / finalPrice are a ~60 s Chainlink average up to the boundary, not
# the spot at it (edge study: spot is off by ~$30 on BTC, the 60 s average by <1 bp).
K_AVG_S = 60.0
DEFAULT_MARKETS = "btc-5m,eth-5m,sol-5m,xrp-5m,eth-15m,sol-15m,xrp-15m"
DEFAULT_TAU = {"5m": (60.0, 240.0), "15m": (60.0, 360.0)}


def parse_markets(spec: str | None, asset: str = "btc", window: str = "15m") -> list[tuple[str, str]]:
    """'btc-15m,eth-15m' -> [('btc','15m'), ('eth','15m')]."""
    if not spec:
        return [(asset.lower(), window)]
    out = []
    for part in spec.split(","):
        part = part.strip().lower()
        if not part:
            continue
        a, w = part.rsplit("-", 1)
        if w not in WINDOW_S:
            raise ValueError(f"ventana desconocida en '{part}' (usa 5m o 15m)")
        out.append((a, w))
    return out


class CsvLog:
    def __init__(self, path: Path, fields: list[str]):
        self.path, self.fields = path, fields
        new = not path.exists()
        self.f = open(path, "a", newline="")
        self.w = csv.DictWriter(self.f, fieldnames=fields, extrasaction="ignore")
        if new:
            self.w.writeheader()
            self.f.flush()

    def write(self, row: dict):
        self.w.writerow(row)
        self.f.flush()


def _r(x, n=4):
    if x is None:
        return None
    x = float(x)
    return round(x, n) if np.isfinite(x) else None


class LiquidityLedger:
    """Our paper fills never touch the real book. Shares we took at a price stay
    unavailable and come back with a half-life (makers requoting); a level that
    disappears from the book takes our consumption with it."""

    def __init__(self, half_life_s: float = 20.0):
        self.h = half_life_s
        self.taken: dict[str, dict[float, list]] = {}

    def effective(self, token: str, book, now: float) -> dict:
        lv = self.taken.get(token, {})
        prices = {p for p, _ in book.asks}
        out = {}
        for p in list(lv):
            s, t = lv[p]
            rem = s * 0.5 ** ((now - t) / self.h)
            if p not in prices or rem < 0.01:
                lv.pop(p)
                continue
            out[p] = rem
        return out

    def record(self, token: str, before: dict, after: dict, now: float):
        lv = self.taken.setdefault(token, {})
        for p, v in after.items():
            if v - before.get(p, 0.0) > 1e-9:
                lv[p] = [v, now]


class MarketRunner:
    """One recurring market (asset x window), e.g. btc-15m."""

    def __init__(self, eng: "PaperTrader", asset: str, window: str, model: VolStackModel, model_name: str):
        self.eng, self.asset, self.window = eng, asset, window
        self.key = f"{asset}-{window}"
        self.W = WINDOW_S[window]
        self.model, self.model_name = model, model_name
        tr = (eng.tau_ranges or {}).get(window)
        if tr:
            self.cfg = replace(eng.cfg, min_tau_s=tr[0], max_tau_s=tr[1])
        else:  # max_tau is given for 15-min windows ("skip the first 60 s" = 840); shift it for 5-min ones
            mt = eng.cfg.max_tau_s
            self.cfg = replace(eng.cfg, max_tau_s=mt - (900 - self.W) if mt <= 900 else mt)
        self.binance = eng.binance[asset]
        self.cl = eng.chainlink.get(f"{asset}/usd") if eng.chainlink is not None else None
        self.hist_bars: pd.DataFrame | None = None
        self.error: str | None = None
        self._feat_cache = (None, None)
        self.cur_start = None
        self.market = None
        self.pos: Position | None = None
        self.K, self.k_src = None, None
        self.basis: float | None = None  # Binance - Chainlink, EMA
        self.next_market_try = 0.0
        self.next_ptb_try = 0.0
        self._rest_books = (0.0, None, None)
        self._twap: list = []
        self.series: deque = deque(maxlen=int(self.W / SERIES_EVERY_S) + 120)  # [t, S, p, mid_up, edge_up, edge_dn]
        self.past: deque = deque(maxlen=PAST_WINDOWS)  # thinned [t, p, mid_up] of the windows already closed
        self._last_series = 0.0
        self._last_tick_log = 0.0
        self.state: dict = {"key": self.key, "asset": asset.upper(), "window": window, "status": "arrancando"}
        self.pos_state: dict = {}
        self.ladder: dict = {}
        self.fill_edges: dict = {}

    # ------------------------------------------------------------ helpers
    def _archive(self):
        """Keep a thinned copy of the window that ends, so a panel opened later still draws it."""
        pts = [x for x in self.series if x[2] is not None]
        if len(pts) >= 8:
            self.past.append([[x[0], x[2], x[3]] for x in pts[::max(1, len(pts) // PAST_POINTS)]])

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

    def _model_view(self, X, tau_s) -> dict:
        """What the pricing used this tick, for the panel: sigma of ln(settlement / S), the Student-t
        parameters and the HAR inputs (realised vol per minute over each lag) with their weights."""
        try:
            mdl, har = self.model, self.model.har
            tm = max(tau_s / 60.0, 1.0)
            v = float(mdl.var_eff(X, np.array([tau_s]))[0])
            nu, c = (float(x) for x in mdl.tcal.at(tm))
            taus = np.asarray(har.taus, dtype=float)
            t = float(np.clip(tm, taus[0], taus[-1]))
            j = int(np.clip(np.searchsorted(taus, t, side="right") - 1, 0, len(taus) - 1))
            j2 = min(j + 1, len(taus) - 1)
            w = (t - taus[j]) / max(taus[j2] - taus[j], 1e-12) if j2 > j else 0.0
            b = (1 - w) * np.asarray(har.coefs[har.taus[j]]) + w * np.asarray(har.coefs[har.taus[j2]])
            n = len(har.spec.lags)
            return {"sig": round(v ** 0.5, 7), "nu": round(nu, 2), "c": round(c * self.eng.scale, 4),
                    "har": {"lags": list(har.spec.lags),
                            "rv": [round(float(np.exp(x)) ** 0.5, 7) for x in X[0, 1:1 + n]],
                            "w": [round(float(x), 3) for x in b[1:1 + n]],
                            "fc": round(float(har.predict_rate(X, np.array([tm]))[0]) ** 0.5, 7)}}
        except Exception:  # noqa: BLE001  (the panel just shows a dash)
            return {}

    def _price_to_beat(self, start, df):
        """Chainlink average of the K_AVG_S seconds before the start if we were listening
        then (that is how Polymarket sets it), else (Binance open, approximate)."""
        cl = self.cl
        if cl is not None and cl.covers(start - K_AVG_S) and cl.ts >= start:
            p = cl.average(start - K_AVG_S - 0.5, start - 0.5)  # prints in [start-60, start)
            if p is not None:
                return p, "chainlink"
        t = pd.Timestamp(start, unit="s", tz="UTC")
        if t in df.index:
            return float(df.loc[t, "open"]), "binance_aprox"
        return None, None

    def _spot(self, now):
        b = self.binance.price
        cl = self.cl
        if cl is not None and cl.fresh(now) and b is not None and now - self.binance.ts < 5:
            d = b - cl.price
            self.basis = d if self.basis is None else 0.98 * self.basis + 0.02 * d
        if self.k_src == "binance_aprox" or self.k_src == "test":
            return b, "binance"
        if cl is not None and cl.fresh(now):
            return cl.price, "chainlink"
        if self.basis is not None:
            return b - self.basis, "binance-ajustado"
        return b, "binance"

    def _tradeable(self, s_src) -> tuple[bool, str]:
        if self.k_src in K_TRUSTED and s_src == "binance":
            return False, "Chainlink caído y sin base medida: S y K no son comparables"
        if self.k_src == "binance_aprox" and self.eng.strict_k:
            return False, "precio a batir sin confirmar (entré a mitad de ventana)"
        return True, ""

    def _open_value(self, p: float | None) -> float:
        if self.pos is None or p is None:
            return 0.0
        return self.pos.up * p + self.pos.dn * (1 - p)

    async def _books(self, session, now):
        m = self.market
        bs = self.eng.books
        if bs is not None and bs.has(m.up_token) and bs.has(m.down_token):
            return bs.book(m.up_token), bs.book(m.down_token), "ws"
        t, bu, bd = self._rest_books
        if now - t >= 1.0 or bu is None:
            bu, bd = await asyncio.gather(fetch_book(session, m.up_token), fetch_book(session, m.down_token))
            self._rest_books = (now, bu, bd)
        return bu, bd, "rest"

    def _roll(self, start, session):
        m, pos = self.market, self.pos
        if m is not None and pos is not None and pos.spent > 0:
            self.eng.pending[m.slug] = {"pos": pos, "est": None, "key": self.key}
            asyncio.create_task(self.eng._settle(session, self, m, pos, self.K))
        if m is not None and self.eng.books is not None:
            old = [m.up_token, m.down_token]
            asyncio.get_running_loop().call_later(30, self.eng.books.forget, old)
        self.cur_start, self.market, self.pos = start, None, Position()
        self.K, self.k_src = None, None
        self._twap, self._rest_books = [], (0.0, None, None)
        self._archive()
        self.series.clear()
        self.ladder, self.pos_state = {}, {}
        self.state = {"key": self.key, "asset": self.asset.upper(), "window": self.window,
                      "status": "buscando el mercado de esta ventana"}

    # --------------------------------------------------------------- step
    async def step(self, now: float, session):
        eng = self.eng
        if self.error or self.hist_bars is None or self.binance.price is None:
            return
        start = window_start(now, self.window)
        if start != self.cur_start:
            self._roll(start, session)
        if self.market is None:
            if now < self.next_market_try:
                return
            self.next_market_try = now + 2.0
            try:
                m = await fetch_market(session, self.asset, self.window, start)
                eng.poly_ok, eng.poly_err = True, None
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {e}"
                if err != eng.poly_err:
                    eng.say(f"no llego a la API de Polymarket ({err})")
                eng.poly_ok, eng.poly_err = False, err
                return
            if m is None:
                self.state["status"] = "el mercado de esta ventana aún no aparece"
                return
            self.market = m
            if m.fees_enabled:
                self.cfg.fee_rate, self.cfg.fee_exponent = m.fee_rate, m.fee_exponent
            if eng.books is not None:
                eng.books.watch([m.up_token, m.down_token])
            eng.say(f"[{self.key}] nuevo mercado {m.slug} · comisión {m.fee_rate:.0%}")
        m = self.market
        X, df = self._features()
        if self.K is None or self.k_src not in K_TRUSTED + ("test",):
            K, src = self._price_to_beat(start, df)
            if src not in K_TRUSTED and now >= self.next_ptb_try and src != "test":
                self.next_ptb_try = now + 20.0
                try:
                    off = await fetch_price_to_beat(session, m.slug,
                                                    market_slug(self.asset, self.window, start - self.W))
                except Exception:  # noqa: BLE001
                    off = None
                if off is not None:
                    K, src = off, "polymarket"
            if K is None:
                self.state["status"] = "esperando el precio a batir"
                return
            if src != self.k_src:
                if self.k_src == "binance_aprox":
                    eng.say(f"[{self.key}] precio a batir confirmado ({src}): {K:,.2f}")
                self.K, self.k_src = K, src
        S, s_src = self._spot(now)
        if S is None:
            return
        tau_s = m.end_ts - now
        center = None
        if tau_s < self.model.twap_s:
            self._twap.append(S)
            center = twap_expected_log(S, tau_s, self.model.twap_s, np.mean(self._twap))
        p = float(self.model.prob_up(np.array([S]), np.array([self.K]), X, np.array([tau_s]),
                                     log_center=center, scale=eng.scale)[0])
        try:
            bu, bd, bsrc = await self._books(session, now)
            eng.poly_ok, eng.poly_err = True, None
        except Exception as e:  # noqa: BLE001
            eng.poly_ok, eng.poly_err = False, f"order book: {type(e).__name__}: {e}"
            return
        ok, why = self._tradeable(s_src)
        cfg = self.cfg
        equity = eng.equity(p_by_key={self.key: p})
        cfg.bankroll = max(equity, 0.0)  # Kelly sizes on current (fake) equity
        if ok:
            for order in decide(p, bu, bd, self.pos, tau_s, now, cfg, cash=eng.account.cash):
                tok, bk = (m.up_token, bu) if order.side == "UP" else (m.down_token, bd)
                before = eng.ledger.effective(tok, bk, now)
                used = dict(before)
                fill = execute(order, bk, cfg, consumed=used)
                if fill is None:
                    continue
                eng.ledger.record(tok, before, used, now)
                self.pos.apply(fill)
                eng.account.buy(fill.cost)
                if order.reason == "value":
                    self.pos.last_value_ts = now
                e, n = self.fill_edges.get(m.slug, (0.0, 0))
                self.fill_edges[m.slug] = (e + fill.edge * fill.shares, n + 1)
                eng.on_fill(self, m, fill, tau_s, now)
        rate, expo = cfg.fee_rate, cfg.fee_exponent
        eu = p - float(all_in_cost(bu.best_ask, rate, expo)) if bu.best_ask else None
        ed = (1 - p) - float(all_in_cost(bd.best_ask, rate, expo)) if bd.best_ask else None
        spread = bu.best_ask - bu.best_bid if bu.best_ask and bu.best_bid else None
        liquid = spread is not None and spread <= 0.10
        mid_up = (bu.best_ask + bu.best_bid) / 2 if liquid else None  # an empty book has no meaningful mid
        if now - self._last_series >= SERIES_EVERY_S:
            self._last_series = now
            self.series.append([round(now, 2), _r(S, 2 if S > 100 else 6), round(p, 4), _r(mid_up), _r(eu), _r(ed)])
        if eng.record is not None and now - self._last_tick_log >= 1:
            eng.record.write(json.dumps({"ts": now, "slug": m.slug, "S": S, "src": s_src, "K": self.K,
                                         "up_asks": bu.asks[:10], "up_bids": bu.bids[:10],
                                         "dn_asks": bd.asks[:10], "dn_bids": bd.bids[:10]}) + "\n")
        self.state = {
            "key": self.key, "asset": self.asset.upper(), "window": self.window, "status": "operando" if ok else why,
            "tradeable": ok, "slug": m.slug, "question": m.question, "start": m.start_ts, "end": m.end_ts,
            "tau": round(tau_s, 2), "S": _r(S, 2 if S > 100 else 5), "K": _r(self.K, 2 if self.K > 100 else 5),
            "s_src": s_src, "k_src": self.k_src, "basis": _r(self.basis, 2), "p_up": round(p, 4),
            "ask_up": bu.best_ask, "bid_up": bu.best_bid, "ask_dn": bd.best_ask, "bid_dn": bd.best_bid,
            "edge_up": _r(eu), "edge_dn": _r(ed), "fee_rate": cfg.fee_rate, "books": bsrc,
            "liquid": liquid, "mid_up": _r(mid_up), "spread": _r(spread),
            "min_edge": cfg.min_edge, "model": self.model_name,
            "band": [cfg.min_price, cfg.max_price], "tau_window": [cfg.min_tau_s, cfg.max_tau_s],
            **self._model_view(X, tau_s),
        }
        pos = self.pos
        self.pos_state = {
            "up": _r(pos.up, 2), "up_avg": _r(pos.avg("UP")), "dn": _r(pos.dn, 2), "dn_avg": _r(pos.avg("DOWN")),
            "spent": _r(pos.spent, 2), "matched": _r(pos.matched, 2),
            "pnl_if_up": _r(pos.pnl(True), 2), "pnl_if_down": _r(pos.pnl(False), 2),
            "value": _r(pos.up * p + pos.dn * (1 - p) - pos.spent, 2),
        }
        self.ladder = {"up": {"asks": bu.asks[:8], "bids": bu.bids[:8]},
                       "dn": {"asks": bd.asks[:8], "bids": bd.bids[:8]}}
        if now - self._last_tick_log >= 5:
            self._last_tick_log = now
            eng.ticks.write({"ts": now, "market": self.key, "slug": m.slug, "tau_s": round(tau_s, 1), "S": S,
                             "K": self.K, "src": f"{s_src}/{self.k_src}", "p_up": round(p, 4),
                             "ask_up": bu.best_ask, "ask_dn": bd.best_ask, "edge_up": _r(eu), "edge_dn": _r(ed)})

    def trades(self, since: float = 0.0, limit: int = 40) -> list:
        bs = self.eng.books
        if bs is None or self.market is None:
            return []
        out = []
        for tok, side in ((self.market.up_token, "UP"), (self.market.down_token, "DOWN")):
            for ts, price, size, taker in bs.trades.get(tok, []):
                if ts > since:
                    out.append([round(ts, 3), side, price, round(size, 2), taker])
        out.sort(key=lambda x: x[0])
        return out[-limit:]

    def view(self, series_since: float | None = None, trades_since: float = 0.0) -> dict:
        ser = list(self.series)
        if series_since is not None:
            ser = [x for x in ser if x[0] > series_since]
        out = {"state": self.state, "position": self.pos_state, "ladder": self.ladder,
               "series": ser, "trades": self.trades(trades_since)}
        if series_since is None:  # full view only: afterwards the panel archives the windows it sees close
            out["past"] = list(self.past)
        return out


class PaperTrader:
    mode = "paper"  # "demo" in DemoTrader: the panel then says the data is made up

    def __init__(self, model: VolStackModel, cfg: StrategyConfig, asset="btc", window="15m",
                 markets: list[tuple[str, str]] | None = None, models: dict | None = None,
                 out_dir="runs", record=False, use_chainlink=True, start_balance=1000.0,
                 reset_balance=False, port: int | None = 8765, open_browser=False,
                 use_ws_books=True, strict_k=False, size_pct: tuple | None = None,
                 scale: float = 1.0, tau_ranges: dict | None = None):
        self.cfg = cfg
        self.markets = markets or [(asset.lower(), window)]
        self.port, self.open_browser, self.strict_k = port, open_browser, strict_k
        self.scale, self.tau_ranges = scale, tau_ranges
        self.out = Path(out_dir) / time.strftime("paper_%Y%m%d_%H%M%S")
        self.out.mkdir(parents=True, exist_ok=True)
        self.account = Account.load_or_new(Path(out_dir) / "account.json", start_balance, reset_balance)
        if size_pct is not None:
            base = self.account.cash
            if size_pct[0]:
                cfg.max_trade_usd = base * size_pct[0] / 100
            if size_pct[1]:
                cfg.max_market_usd = base * size_pct[1] / 100
        assets = sorted({a for a, _ in self.markets})
        self.binance = {a: BinanceFeed(symbol=f"{a}usdt") for a in assets}
        self.chainlink = ChainlinkHub([f"{a}/usd" for a in assets]) if use_chainlink else None
        self.books = BookStream() if use_ws_books else None
        self.ledger = LiquidityLedger()
        models = models or {}
        tag = f" ×{scale:g}" if scale != 1 else ""
        self.runners = [MarketRunner(self, a, w, models.get(a, model), ("propio" if a in models else "BTC") + tag)
                        for a, w in self.markets]
        self.record = gzip.open(self.out / "books.jsonl.gz", "at") if record else None
        self.ticks = CsvLog(self.out / "ticks.csv", ["ts", "market", "slug", "tau_s", "S", "K", "src", "p_up",
                                                     "ask_up", "ask_dn", "edge_up", "edge_dn"])
        self.fills = CsvLog(self.out / "fills.csv", ["ts", "market", "slug", "side", "shares", "avg_price", "fee",
                                                     "cost", "reason", "model_value", "edge", "tau_s"])
        self.settles = CsvLog(self.out / "settlements.csv", ["market", "slug", "K", "up_won", "source", "up", "dn",
                                                             "spent", "pnl", "cash"])
        self.pending: dict = {}
        self.started = time.time()
        self.poly_ok, self.poly_err = None, None
        self.fill_log: deque = deque(maxlen=200)
        self.log: deque = deque(maxlen=200)
        self._seq = 0
        self.equity_hist: deque = deque(maxlen=7200)  # [t, equity] once a second
        self._last_eq = 0.0
        with open(self.out / "config.json", "w") as f:
            json.dump({"cfg": asdict(cfg), "markets": [f"{a}-{w}" for a, w in self.markets]}, f, indent=1)

    # ------------------------------------------------------------ helpers
    def _next(self) -> int:
        self._seq += 1
        return self._seq

    def say(self, msg: str):
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        self.log.append({"id": self._next(), "t": time.time(), "msg": msg})
        print(line, flush=True)

    _say = say

    def equity(self, p_by_key: dict | None = None) -> float:
        """Cash + open positions marked at the market mid (the model's own price only
        when the book is empty), + pending settlements at their estimate or cost."""
        v = self.account.cash
        for r in self.runners:
            mark = r.state.get("mid_up")
            if mark is None:
                mark = (p_by_key or {}).get(r.key, r.state.get("p_up"))
            v += r._open_value(mark)
        for item in self.pending.values():
            v += item["est"] if item["est"] is not None else item["pos"].spent
        return v

    def on_fill(self, r: MarketRunner, m, fill, tau_s, now):
        row = {"ts": now, "market": r.key, "slug": m.slug, "tau_s": round(tau_s, 1), **asdict(fill)}
        self.fills.write(row)
        pos = r.pos
        after = {} if pos is None else {"up": _r(pos.up, 2), "dn": _r(pos.dn, 2),
                                         "up_avg": _r(pos.avg("UP")), "dn_avg": _r(pos.avg("DOWN"))}
        self.fill_log.append({"id": self._next(), **{k: (_r(v) if isinstance(v, float) else v) for k, v in row.items()},
                              **after})
        self.say(f"[{r.key}] COMPRA {fill.side} {fill.shares:,.1f} acc @ {fill.avg_price:.3f} "
                 f"coste ${fill.cost:,.2f} edge {fill.edge:+.3f} ({fill.reason})")

    def feeds(self) -> dict:
        now = time.time()
        return {"binance": all(b.connected and b.price is not None for b in self.binance.values()),
                "chainlink": None if self.chainlink is None else bool(
                    self.chainlink.connected and all(s.fresh(now, 10) for s in self.chainlink.series.values())),
                "polymarket": self.poly_ok, "polymarket_error": self.poly_err,
                "books_ws": None if self.books is None else self.books.connected,
                "book_msgs": None if self.books is None else self.books.msgs}

    # ------------------------------------------------------------ dashboard
    def _account_view(self) -> dict:
        stats = self.account.stats(self.equity() - self.account.cash)
        return {k: _r(v, 6) if isinstance(v, float) else v for k, v in stats.items()}

    def _cfg_view(self) -> dict:
        c = self.cfg
        return {"min_edge": c.min_edge, "max_trade": c.max_trade_usd, "max_market": c.max_market_usd,
                "pair_lock": c.pair_lock, "kelly": c.kelly_fraction, "band": [c.min_price, c.max_price]}

    def snapshot(self) -> dict:
        """Full state (also the first websocket message)."""
        return {
            "type": "full", "mode": self.mode, "now": time.time(), "started": self.started, "seq": self._seq,
            "feeds": self.feeds(), "cfg": self._cfg_view(), "account": self._account_view(),
            "markets": [r.view() for r in self.runners],
            "pending": [{"slug": k, "market": v["key"], "spent": _r(v["pos"].spent, 2)} for k, v in self.pending.items()],
            "equity": list(self.equity_hist), "equity_curve": self.account.equity_curve[-500:],
            "fills": list(self.fill_log)[-200:], "settlements": self.account.settled[-SETTLED_SENT:],
            "log": list(self.log)[-80:],
        }

    def delta(self, cur: dict) -> dict:
        """Only what changed since the cursor `cur` (per websocket connection)."""
        mk = []
        for r in self.runners:
            last = cur.setdefault("series", {}).get(r.key, 0.0)
            lt = cur.setdefault("trades", {}).get(r.key, 0.0)
            v = r.view(series_since=last, trades_since=lt)
            if v["series"]:
                cur["series"][r.key] = v["series"][-1][0]
            if v["trades"]:
                cur["trades"][r.key] = v["trades"][-1][0]
            mk.append(v)
        eq = [x for x in self.equity_hist if x[0] > cur.get("eq", 0.0)]
        if eq:
            cur["eq"] = eq[-1][0]
        fills = [f for f in self.fill_log if f["id"] > cur.get("fill", 0)]
        logs = [x for x in self.log if x["id"] > cur.get("log", 0)]
        if fills:
            cur["fill"] = fills[-1]["id"]
        if logs:
            cur["log"] = logs[-1]["id"]
        out = {"type": "delta", "now": time.time(), "feeds": self.feeds(), "account": self._account_view(),
               "markets": mk, "equity": eq, "fills": fills, "log": logs,
               "pending": [{"slug": k, "market": v["key"], "spent": _r(v["pos"].spent, 2)}
                           for k, v in self.pending.items()]}
        n = len(self.account.settled)
        if n != cur.get("settled"):
            cur["settled"] = n
            out["settlements"] = self.account.settled[-SETTLED_SENT:]
            out["equity_curve"] = self.account.equity_curve[-500:]
        return out

    async def _serve(self):
        from aiohttp import WSMsgType, web

        dumps = lambda o: json.dumps(o, default=str, separators=(",", ":"))  # noqa: E731

        async def index(_):
            return web.Response(text=DASHBOARD_HTML.read_text(encoding="utf-8"), content_type="text/html")

        async def state(_):
            return web.json_response(self.snapshot(), dumps=dumps)

        async def ws_handler(request):
            ws = web.WebSocketResponse(heartbeat=20, compress=False)
            await ws.prepare(request)
            snap = self.snapshot()
            cur = {"series": {m["state"]["key"]: (m["series"][-1][0] if m["series"] else 0.0) for m in snap["markets"]},
                   "trades": {m["state"]["key"]: (m["trades"][-1][0] if m["trades"] else 0.0) for m in snap["markets"]},
                   "eq": snap["equity"][-1][0] if snap["equity"] else 0.0,
                   "fill": snap["fills"][-1]["id"] if snap["fills"] else 0,
                   "log": snap["log"][-1]["id"] if snap["log"] else 0,
                   "settled": len(self.account.settled)}
            await ws.send_str(dumps(snap))

            async def pusher():
                while not ws.closed:
                    await asyncio.sleep(PUSH_S)
                    await ws.send_str(dumps(self.delta(cur)))

            task = asyncio.create_task(pusher())
            try:
                async for msg in ws:
                    if msg.type == WSMsgType.ERROR:
                        break
            finally:
                task.cancel()
            return ws

        async def glass(_):  # the previous panel
            return web.Response(text=DASHBOARD_GLASS.read_text(encoding="utf-8"), content_type="text/html")

        app = web.Application()
        app.router.add_get("/", index)
        app.router.add_get("/glass", glass)
        app.router.add_get("/api/state", state)
        app.router.add_get("/ws", ws_handler)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", self.port).start()
        url = f"http://127.0.0.1:{self.port}"
        self.say(f"panel en {url}")
        if self.open_browser:
            import webbrowser
            webbrowser.open(url)
        return runner

    # ---------------------------------------------------------------- run
    async def _warmup(self):
        async def one(asset):
            try:
                return asset, await asyncio.to_thread(fetch_binance_recent, 1500, f"{asset.upper()}USDT"), None
            except Exception as e:  # noqa: BLE001
                return asset, None, f"{type(e).__name__}: {e}"

        res = await asyncio.gather(*(one(a) for a in self.binance))
        for asset, bars, err in res:
            for r in self.runners:
                if r.asset == asset:
                    r.hist_bars, r.error = bars, err
                    if err:
                        r.state["status"] = f"sin velas de Binance: {err}"
                        self.say(f"[{r.key}] desactivado: sin velas de Binance ({err})")

    async def run(self, duration_s: float | None = None):
        import aiohttp

        runner = await self._serve() if self.port else None
        self.say(f"calentando con velas de Binance ({', '.join(m for m in self.binance)}) ... carpeta {self.out}")
        await self._warmup()
        tasks = [asyncio.create_task(b.run()) for b in self.binance.values()]
        if self.chainlink is not None:
            tasks.append(asyncio.create_task(self.chainlink.run()))
        if self.books is not None:
            tasks.append(asyncio.create_task(self.books.run()))
        self.say("mercados: " + ", ".join(r.key for r in self.runners))
        t_end = None if duration_s is None else time.time() + duration_s
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            while t_end is None or time.time() < t_end:
                await asyncio.sleep(TICK_S - (time.time() % TICK_S))
                now = time.time()
                for r in self.runners:
                    try:
                        await r.step(now, session)
                    except Exception as e:  # noqa: BLE001
                        msg = f"{type(e).__name__}: {e}"
                        if r.state.get("status") != msg:
                            self.say(f"[{r.key}] error: {msg}")
                        r.state["status"] = msg
                if now - self._last_eq >= 1.0:
                    self._last_eq = now
                    self.equity_hist.append([round(now, 1), round(self.equity(), 4)])
        for t in tasks:
            t.cancel()
        if runner is not None:
            await runner.cleanup()

    async def _settle(self, session, r: MarketRunner, market, pos: Position, K: float):
        end = market.end_ts
        await asyncio.sleep(max(0.0, end + 3 - time.time()))
        own, src = None, None
        if r.cl is not None and r.k_src != "binance_aprox":
            avg = r.cl.average(end - r.model.twap_s, end)
            if avg is not None:
                own, src = avg >= K, "estimación propia (Chainlink)"
        if own is None and r.binance.price is not None:
            own, src = r.binance.price >= K, "estimación propia (Binance)"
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
        e, n = r.fill_edges.pop(market.slug, (0.0, 0))
        self.pending.pop(market.slug, None)
        pnl = self.account.settle(market.slug, pos.spent, payout, up_won, e, src, n,
                                  equity=self.equity() + payout, market=r.key)
        self.settles.write({"market": r.key, "slug": market.slug, "K": K, "up_won": up_won, "source": src,
                            "up": round(pos.up, 2), "dn": round(pos.dn, 2), "spent": round(pos.spent, 2),
                            "pnl": round(pnl, 2), "cash": round(self.account.cash, 2)})
        self.say(f"[{r.key}] LIQUIDADO {market.slug}: {'UP' if up_won else 'DOWN'} ({src}) "
                 f"P&L ${pnl:+,.2f} · saldo ${self.account.cash:,.2f}")


def load_models(default_path: str, assets, per_asset: bool = False) -> tuple[VolStackModel, dict]:
    """models/model.json for every asset; with `per_asset`, models/model_<asset>.json where one exists.

    The edge study validated the BTC model (scale x0.75) on ETH/SOL/XRP; the per-asset
    fits are not validated yet, so they are opt-in."""
    base = VolStackModel.load(default_path)
    per = {}
    for a in assets if per_asset else ():
        p = Path(default_path).with_name(f"model_{a}.json")
        if a != "btc" and p.exists():
            per[a] = VolStackModel.load(p)
    return base, per


def run_paper(model_path: str, cfg: StrategyConfig, duration_s: float | None = None, markets=None,
              per_asset_models: bool = False, **kw):
    markets = markets or [(kw.pop("asset", "btc"), kw.pop("window", "15m"))]
    model, per = load_models(model_path, {a for a, _ in markets}, per_asset_models)
    trader = PaperTrader(model, cfg, markets=markets, models=per, **kw)
    try:
        asyncio.run(trader.run(duration_s))
    except KeyboardInterrupt:
        print("\nparado. El saldo ficticio queda guardado en", trader.account.path)
