"""The live feeds against sockets of our own: cuts, silences and minutes heard by halves."""
import asyncio
import gc
import json
import time

import numpy as np
import pandas as pd
import pytest
import websockets

import volstack.feeds as feeds
import volstack.paper as paper
import volstack.polymarket as polymarket
from volstack.feeds import BinanceFeed, ChainlinkHub, ChainlinkSeries
from volstack.polymarket import BookStream
from volstack.strategy import StrategyConfig

M = 1_795_800_000          # a round minute


def listen(feed, handler, until, monkeypatch, where, timeout=5.0):
    """Run `feed` against a local server that answers with `handler(ws, number of the connection)`."""
    seen, dropped = [], []

    async def served(ws):
        seen.append(time.monotonic())
        await handler(ws, len(seen))

    async def go():
        asyncio.get_running_loop().set_exception_handler(lambda _, what: dropped.append(what["message"]))
        async with websockets.serve(served, "127.0.0.1", 0) as server:
            url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            module, name = where
            monkeypatch.setattr(module, name, [url] if isinstance(getattr(module, name), list) else url)
            task = asyncio.create_task(feed.run())
            end = time.monotonic() + timeout
            while not until() and time.monotonic() < end:
                await asyncio.sleep(0.01)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        gc.collect()
    asyncio.run(go())
    assert until(), "it did not happen in time"
    assert dropped == []                       # nobody is left reading when the feed is stopped
    return seen


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(feeds, "SILENCE_S", 0.3)
    for module in (feeds, polymarket):
        monkeypatch.setattr(module, "RETRY_S", 0.05)


def trade(second, price, qty=1.0):
    return json.dumps({"T": (M + second) * 1000, "p": str(price), "q": str(qty)})


# ------------------------------------------------------------------ Binance
def test_only_the_minutes_heard_whole_become_candles(monkeypatch):
    """Connected at second 30: that minute is missing half of its trades. Cut at 200: so is that one."""
    async def server(ws, n):
        said = [(30, 100), (65, 101), (90, 103), (110, 99), (125, 100), (185, 98)] if n == 1 else [(200, 97), (241, 96), (305, 95)]
        for second, price in said:
            await ws.send(trade(second, price))
        if n > 1:
            await ws.wait_closed()
    b = BinanceFeed()
    listen(b, server, lambda: b.price == 95.0, monkeypatch, (feeds, "BINANCE_WS"))
    assert [(t - M, o, h, lo, c) for t, o, h, lo, c, _ in b.bars] == [(60, 101, 103, 99, 99), (120, 100, 100, 100, 100),
                                                                       (240, 96, 96, 96, 96)]


def test_a_server_that_hangs_up_is_not_called_nonstop(monkeypatch):
    monkeypatch.setattr(feeds, "RETRY_S", 0.2)
    calls = []

    async def server(ws, n):
        calls.append(n)
    b = BinanceFeed()
    seen = listen(b, server, lambda: len(calls) == 3, monkeypatch, (feeds, "BINANCE_WS"))
    assert min(np.diff(seen)) >= 0.19 and not b.connected


def test_the_clock_of_the_computer_is_compared_with_binance():
    b = BinanceFeed()
    for i in range(30):
        b._on_trade(time.time() - 8 - i % 3, 100.0, 1.0)      # 8 s behind at best: the clock, not the network
    assert b.heard == 30 and b.lag == pytest.approx(8, abs=0.2)
    b._join()
    b._on_trade(time.time(), 100.0, 1.0)
    assert b.heard == 1 and b.lag == pytest.approx(0, abs=0.2)


# ---------------------------------------------------------------- Chainlink
def test_a_socket_that_goes_quiet_is_opened_again(monkeypatch):
    """After the computer sleeps the connection looks open and says nothing: `ws` never raises by itself."""
    async def server(ws, n):
        asked = json.loads(await ws.recv())["subscriptions"]
        assert asked[0]["filters"] == "" and json.loads(asked[1]["filters"]) == {"symbol": "btc/usd"}
        await ws.send("hello")                                # not JSON: it is let pass
        await ws.send(json.dumps({"topic": "crypto_prices_chainlink",
                                  "payload": {"symbol": "btc/usd", "timestamp": (M + n) * 1000, "value": 60000 + n}}))
        await ws.wait_closed()
    real = asyncio.sleep
    monkeypatch.setattr(feeds.asyncio, "sleep", lambda s: real(min(s, 0.05)))   # it waits 5 s before calling again
    hub = ChainlinkHub(["btc/usd"])
    listen(hub, server, lambda: hub.series["btc/usd"].price == 60002.0, monkeypatch, (feeds, "RTDS_WS"))
    assert [p for _, p in hub.series["btc/usd"].hist] == [60001.0, 60002.0]


def test_half_a_minute_is_not_the_average_of_the_minute():
    s = ChainlinkSeries("btc/usd")
    for i in range(60):
        if i < 20 or i > 45:
            s.ingest(M + i, 100.0 + i)
    assert s.average(M, M + 59) == pytest.approx(np.mean([100.0 + i for i in range(60) if i < 20 or i > 45]))
    assert s.average(M, M + 59, max_gap=10) is None           # 26 s without a print in the middle
    assert s.average(M + 46, M + 59, max_gap=10) == pytest.approx(152.5)
    assert s.average(M + 46, M + 80, max_gap=10) is None      # nor at the end
    assert s.average(M - 20, M + 10, max_gap=10) is None      # nor at the beginning
    assert s.average(M + 200, M + 260) is None


def test_a_price_to_beat_heard_by_halves_is_not_taken_as_confirmed(tmp_path):
    t = paper.PaperTrader(None, StrategyConfig(), markets=[("btc", "5m")], out_dir=tmp_path, use_ws_books=False, port=None)
    r, ser = t.runners[0], t.chainlink.get("btc/usd")
    for i in range(-80, 3):
        if not -40 < i < -15:
            ser.ingest(M + i, 60000.0 + i)
    df = pd.DataFrame({"open": [59990.0]}, index=pd.to_datetime([M], unit="s", utc=True))
    assert r._price_to_beat(M, df) == (59990.0, "binance_aprox")   # and the simulator does not trade until it is


# --------------------------------------------------------------------- books
def test_the_books_come_back_after_a_cut_and_after_a_silence(monkeypatch):
    async def server(ws, n):
        assert json.loads(await ws.recv()) == {"assets_ids": ["A"], "type": "market"}
        await ws.send(json.dumps([{"event_type": "book", "asset_id": "A", "bids": [],
                                   "asks": [{"price": "0.5", "size": str(n)}]}]))
        if n > 1:                                             # the first one hangs up; the second one goes quiet
            await ws.wait_closed()
    bs = BookStream()
    bs.watch(["A", None])
    seen = listen(bs, server, lambda: bs.has("A") and bs.book("A").best_ask == 0.5 and bs.book("A").asks[0][1] == 3.0,
                  monkeypatch, (polymarket, "CLOB_WS"))
    assert len(seen) == 3 and seen[2] - seen[1] >= 0.3 and bs.connected is False


def test_a_new_market_is_asked_for_at_once(monkeypatch):
    asked = []

    async def server(ws, n):
        asked.append(json.loads(await ws.recv())["assets_ids"])
        if n == 1:
            bs.watch(["B"])
        await ws.wait_closed()
    bs = BookStream()
    bs.watch(["A"])
    listen(bs, server, lambda: len(asked) == 2, monkeypatch, (polymarket, "CLOB_WS"))
    assert asked == [["A"], ["A", "B"]]


# ------------------------------------------------------------------- candles
def frame(minutes):
    p = 60000.0
    return pd.DataFrame({"open": p, "high": p, "low": p, "close": p, "volume": 1.0},
                        index=pd.to_datetime(minutes, unit="s", utc=True))


def test_minutes_without_a_candle_are_counted():
    r, df = paper.MarketRunner, frame(np.arange(M - 7200, M, 60))
    assert r._missing(df, M + 5, 60) == 0
    assert r._missing(df, M + 65, 60) == 0                    # the minute that has just ended still has time to arrive
    assert r._missing(df, M + 71, 60) == 1                    # and now it is late
    assert r._missing(df.drop(df.index[[-3, -10]]), M + 5, 60) == 2


def test_after_the_computer_sleeps_the_missing_candles_are_asked_for(tmp_path, monkeypatch):
    """Eight hours asleep: the candle after the hole carries the whole move of the night. Nothing is bought on that."""
    from types import SimpleNamespace
    now = M + 20.0
    asked = []

    def binance(minutes, symbol):
        asked.append(symbol)
        return frame(np.arange(M - 60 * 1499, M + 60, 60))    # with the minute in progress, half done
    monkeypatch.setattr(paper, "fetch_binance_recent", binance)
    monkeypatch.setattr(paper.time, "time", lambda: now)
    model = SimpleNamespace(har=SimpleNamespace(spec=SimpleNamespace(lags=(1, 5, 15, 60, 240, 1440))))
    t = paper.PaperTrader(model, StrategyConfig(), markets=[("btc", "5m"), ("btc", "15m")], out_dir=tmp_path,
                          use_ws_books=False, port=None)
    for r in t.runners:
        r.hist_bars, r.k_src = frame(np.arange(M - 60 * 2000, M - 8 * 3600, 60)), "chainlink"
    b = t.binance["btc"]
    b.bars.extend((m, 6e4, 6e4, 6e4, 6e4, 1.0) for m in range(M - 180, M, 60))
    assert t.runners[0]._tradeable("chainlink", now, t.runners[0]._bars_df()) == (False, "faltan velas de Binance: pidiéndolas")

    async def go():
        t._look_after(now, None)
        t._look_after(now + 1, None)                          # it does not ask twice in a row
        await asyncio.gather(*t._tasks)
    asyncio.run(go())
    assert asked == ["BTCUSDT"]
    for r in t.runners:
        df = r._bars_df()
        assert df.index[-1] == pd.Timestamp(M - 60, unit="s", tz="UTC") and r._missing(df, now, 1440) == 0
        assert r._tradeable("chainlink", now, df) == (True, "")
        assert r._tradeable("binance-ajustado", now, df) == (False, "sin precio reciente de Chainlink ni de Binance")
    b.price, b.ts = 60000.0, now - 1
    assert t.runners[0]._tradeable("binance-ajustado", now, df) == (True, "")


def test_a_clock_that_is_off_is_said_once(tmp_path):
    t = paper.PaperTrader(None, StrategyConfig(), out_dir=tmp_path, use_ws_books=False, port=None)
    t.binance["btc"].heard, t.binance["btc"].lag = 40, -7.2
    t._look_after(time.time(), None)
    t._look_after(time.time(), None)
    assert [x["msg"] for x in t.log] == ["el reloj de este ordenador va -7 s respecto al de Binance: ponlo en hora"]
