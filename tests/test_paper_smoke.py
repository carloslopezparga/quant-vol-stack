"""Offline smoke test of the paper loop with every network call mocked."""
import asyncio
import time

import numpy as np
import pandas as pd

import volstack.paper as paper
from volstack.har import HARSpec
from volstack.model import fit_model
from volstack.polymarket import MarketInfo, window_start
from volstack.strategy import Book, StrategyConfig


def test_paper_loop_runs_and_trades(tmp_path, monkeypatch):
    rng = np.random.default_rng(0)
    n = 3000
    now_min = int(time.time() // 60 * 60)
    idx = pd.to_datetime(np.arange(now_min - 60 * n, now_min, 60), unit="s", utc=True)
    c = 60000 * np.exp(np.cumsum(6e-4 * rng.standard_normal(n)))
    bars = pd.DataFrame({"open": c, "high": c * 1.0004, "low": c * 0.9996, "close": c, "volume": 1.0}, index=idx)
    model = fit_model(bars, HARSpec((1, 5, 15)))

    monkeypatch.setattr(paper, "fetch_binance_recent", lambda minutes, sym: bars)

    async def fake_binance_run(self):
        while True:
            self._on_trade(time.time(), float(c[-1]) * 1.002, 0.1)  # spot 0.2% above K
            await asyncio.sleep(0.2)

    monkeypatch.setattr(paper.BinanceFeed, "run", fake_binance_run)

    async def fake_market(session, asset, window, start):
        return MarketInfo("btc-updown-15m-%d" % start, "0x1", "U", "D", start, start + 900)

    async def fake_book(session, token):  # market still at 50/50 -> big edge on UP
        return Book.from_levels([(0.50, 500)], [(0.48, 500)])

    monkeypatch.setattr(paper, "fetch_market", fake_market)
    monkeypatch.setattr(paper, "fetch_book", fake_book)

    t = paper.PaperTrader(model, StrategyConfig(min_tau_s=0, max_tau_s=1e9), out_dir=tmp_path,
                          use_chainlink=False, use_ws_books=False, port=None, start_balance=500.0)
    t.runners[0]._price_to_beat = lambda start, df: (float(c[-1]), "test")
    asyncio.run(t.run(duration_s=3.5))
    fills = pd.read_csv(t.out / "fills.csv")
    assert len(fills) >= 1 and (fills.side == "UP").all()
    # fake money: cash went down by exactly what was spent, never below zero
    assert abs(t.account.cash - (500.0 - fills.cost.sum())) < 1e-6 and t.account.cash >= 0
    snap = t.snapshot()
    assert snap["account"]["start"] == 500.0 and snap["markets"][0]["state"]["p_up"] > 0.5
    import json; json.dumps(snap, default=str)  # dashboard payload is serialisable
    d = t.delta({})
    assert d["type"] == "delta" and d["markets"][0]["series"]  # websocket delta works from an empty cursor
    json.dumps(d, default=str)
