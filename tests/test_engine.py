"""Pieces of the live engine that need no network: feeds, book stream, liquidity, sizing."""
import pytest

from volstack.feeds import ChainlinkHub
from volstack.paper import LiquidityLedger, parse_markets
from volstack.polymarket import BookStream
from volstack.strategy import UP, Book, Position, StrategyConfig, decide, execute


def test_chainlink_hub_unfiltered_updates_and_snapshot_backfill():
    hub = ChainlinkHub(["btc/usd"])
    hub._ingest({"symbol": "eth/usd", "timestamp": 1_000_000, "value": 1600.0})  # not tracked: ignored
    hub._ingest({"symbol": "btc/usd", "timestamp": 1_000_000, "value": 60000.0})
    hub._ingest({"symbol": "btc/usd", "timestamp": 1_001_000, "value": 60010.0})
    # the filtered-subscription snapshot arrives later with older points
    hub._ingest({"symbol": "btc/usd", "data": [{"timestamp": 998_000, "value": 59990.0},
                                                {"timestamp": 999_000, "value": 59995.0},
                                                {"timestamp": 1_000_000, "value": 60000.0}]})
    s = hub.get("btc/usd")
    assert [t for t, _ in s.hist] == [998.0, 999.0, 1000.0, 1001.0]
    assert s.price == 60010.0 and s.ts == 1001.0  # latest stays the latest
    assert s.covers(999.0) and not s.covers(997.0)
    assert s.price_at(999.5) == 59995.0
    assert "eth/usd" not in hub.series


def test_book_stream_snapshot_then_level_changes():
    bs = BookStream()
    bs._on({"event_type": "price_change", "price_changes": [  # before any snapshot: ignored
        {"asset_id": "A", "price": "0.5", "size": "10", "side": "SELL"}]})
    assert bs.book("A") is None
    bs._on({"event_type": "book", "asset_id": "A",
            "asks": [{"price": "0.52", "size": "100"}, {"price": "0.55", "size": "50"}],
            "bids": [{"price": "0.48", "size": "80"}]})
    bs._on({"event_type": "price_change", "price_changes": [
        {"asset_id": "A", "price": "0.52", "size": "0", "side": "SELL"},    # best ask taken
        {"asset_id": "A", "price": "0.53", "size": "40", "side": "SELL"},
        {"asset_id": "A", "price": "0.49", "size": "25", "side": "BUY"}]})
    b = bs.book("A")
    assert b.asks == [(0.53, 40.0), (0.55, 50.0)]
    assert b.bids == [(0.49, 25.0), (0.48, 80.0)]
    bs._on({"event_type": "last_trade_price", "asset_id": "A", "price": "0.53", "size": "12",
            "side": "BUY", "timestamp": "1795792000000"})
    assert bs.trades["A"][-1][1:3] == (0.53, 12.0)


def test_liquidity_we_took_comes_back_with_half_life():
    led = LiquidityLedger(half_life_s=10.0)
    book = Book.from_levels([(0.40, 100)])
    before = led.effective("T", book, now=0.0)
    used = dict(before)
    from volstack.strategy import Order
    o = Order(UP, limit=0.40, max_shares=1e9, max_usd=1e9, reason="value", model_value=0.6, edge_at_decision=0.1)
    f = execute(o, book, StrategyConfig(), consumed=used)
    led.record("T", before, used, now=0.0)
    assert f.shares == pytest.approx(100)
    assert led.effective("T", book, now=0.0)[0.40] == pytest.approx(100)
    assert led.effective("T", book, now=10.0)[0.40] == pytest.approx(50)   # half back after one half-life
    assert 0.40 not in led.effective("T", Book.from_levels([(0.41, 5)]), now=11.0)  # level gone -> forgotten


def test_kelly_caps_total_exposure_not_each_order():
    cfg = StrategyConfig(bankroll=10_000, kelly_fraction=0.1, max_trade_usd=1e9, max_market_usd=1e9, cooldown_s=0)
    up = Book.from_levels([(0.40, 1e6)])
    dn = Book.from_levels([(0.70, 1e6)])
    pos = Position()
    spent = 0.0
    for i in range(20):  # same signal every tick
        for o in decide(0.60, up, dn, pos, 300, float(i), cfg):
            f = execute(o, up if o.side == UP else dn, cfg)
            if f:
                pos.apply(f)
                spent += f.cost
    cost = 0.40 + 0.07 * 0.40 * 0.60
    target = 0.1 * (0.60 - cost) / (1 - cost) * 10_000
    assert spent == pytest.approx(target, rel=0.02)


def test_parse_markets():
    assert parse_markets("btc-15m, eth-5m") == [("btc", "15m"), ("eth", "5m")]
    assert parse_markets(None, "BTC", "5m") == [("btc", "5m")]
    with pytest.raises(ValueError):
        parse_markets("btc-1h")


def test_demo_runs_offline_and_rolls_windows():
    import asyncio
    import json

    from volstack.demo import DemoTrader
    t = DemoTrader([("btc", "15m"), ("eth", "5m")], speed=600, port=None, seed=1)  # windows of 1.5 s / 0.5 s
    asyncio.run(t.run(duration_s=4.0))
    assert all(r.n >= 2 for r in t.runners)  # windows rolled (and settled whatever was bought)
    assert t.equity_hist and t.snapshot()["account"]["start"] == 335_000.0
    json.dumps(t.snapshot(), default=str)
    json.dumps(t.delta({}), default=str)


def test_snapshot_carries_what_the_panel_draws():
    import asyncio

    from volstack.demo import DemoTrader
    t = DemoTrader([("btc", "15m")], speed=600, port=None, seed=2)
    asyncio.run(t.run(duration_s=2.0))
    snap = t.snapshot()
    assert snap["mode"] == "demo"  # the panel labels made-up data as such
    m = snap["markets"][0]
    assert m["series"] and all(len(x) == 6 for x in m["series"])  # [t, S, p, mid, edge_up, edge_dn]
    assert "past" in m and "past" not in t.delta({})["markets"][0]  # closed windows only in the full snapshot
    st = m["state"]
    assert st["sig"] > 0 and len(st["har"]["rv"]) == len(st["har"]["w"]) == 3  # what the pricing used, for the formula panel
    r = t.runners[0]
    r.series.clear()
    r.series.extend([float(i), 100.0, 0.5, 0.48, 0.0, 0.0] for i in range(300))
    r._archive()
    assert r.past[-1][0] == [0.0, 0.5, 0.48] and 100 <= len(r.past[-1]) <= 160  # thinned [t, p, mid]


def test_price_to_beat_is_the_chainlink_average_before_the_start(tmp_path):
    import numpy as np
    import pandas as pd

    from volstack.paper import PaperTrader
    from volstack.strategy import StrategyConfig
    t = PaperTrader(None, StrategyConfig(), markets=[("btc", "5m")], out_dir=tmp_path, use_ws_books=False, port=None)
    r = t.runners[0]
    start = 1_795_800_000
    ser = t.chainlink.get("btc/usd")
    for i in range(-80, 3):  # one print a second, price = 60000 + i
        ser.ingest(start + i, 60000.0 + i)
    df = pd.DataFrame({"open": [1.0]}, index=pd.to_datetime([start], unit="s", utc=True))
    K, src = r._price_to_beat(start, df)
    assert src == "chainlink"
    assert K == np.mean([60000.0 + i for i in range(-60, 0)])  # [start-60, start), not the spot at start


def test_scale_below_one_sharpens_probabilities():
    import numpy as np
    import pandas as pd

    from volstack.har import HARSpec
    from volstack.model import fit_model
    rng = np.random.default_rng(1)
    n = 4000
    c = 60000 * np.exp(np.cumsum(5e-4 * rng.standard_normal(n)))
    idx = pd.date_range("2026-01-01", periods=n, freq="1min", tz="UTC")
    bars = pd.DataFrame({"open": c, "high": c * 1.0003, "low": c * 0.9997, "close": c, "volume": 1.0}, index=idx)
    m = fit_model(bars, HARSpec((1, 5, 15)))
    from volstack.features import minute_variance
    X = m.har.features_at(minute_variance(bars), bars.index, np.array([n - 1]))
    S, K = np.array([60100.0]), np.array([60000.0])
    p1 = float(m.prob_up(S, K, X, np.array([180.0]))[0])
    p75 = float(m.prob_up(S, K, X, np.array([180.0]), scale=0.75)[0])
    assert 0.5 < p1 < p75 < 1.0


def test_ws_books_are_not_used_when_stale():
    """After a reconnect the old levels stay until a new snapshot; a quiet socket may be half-open."""
    import time as _t

    from volstack.polymarket import BookStream

    bs = BookStream()
    now = _t.time()
    bs.connected, bs.connected_at, bs.last_msg = True, now - 100, now
    bs._on({"event_type": "book", "asset_id": "a", "asks": [{"price": "0.5", "size": "10"}], "bids": []})
    assert bs.fresh("a", _t.time())
    bs.connected_at = _t.time() + 1                    # reconnected after the last snapshot
    assert bs.has("a") and not bs.fresh("a", _t.time() + 1)
    bs.connected_at = now - 100
    assert not bs.fresh("a", _t.time() + 60)           # nothing heard for a minute
    bs.connected = False
    assert not bs.fresh("a", _t.time())
