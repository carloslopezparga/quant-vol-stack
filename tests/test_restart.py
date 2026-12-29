"""The simulator can be closed at any moment: what was open is still there, and is settled, when it opens again."""
import asyncio
import json
import time

import numpy as np
import pandas as pd
import pytest

import volstack.paper as paper
from volstack.account import Account
from volstack.har import HARSpec
from volstack.model import fit_model
from volstack.polymarket import MarketInfo
from volstack.strategy import Book, StrategyConfig

PRICE = 60000.0


def candles(minutes=3000, symbol="BTCUSDT"):
    """The last `minutes` as Binance gives them: up to the one in progress."""
    end = int(time.time() // 60 * 60) + 60
    c = np.exp(np.cumsum(6e-4 * np.random.default_rng(0).standard_normal(minutes)))
    c *= PRICE / c[-1]
    return pd.DataFrame({"open": c, "high": c * 1.0004, "low": c * 0.9996, "close": c, "volume": 1.0},
                        index=pd.to_datetime(np.arange(end - 60 * minutes, end, 60), unit="s", utc=True))


@pytest.fixture(scope="module")
def model():
    return fit_model(candles(), HARSpec((1, 5, 15)), taus=(1, 5, 14))


@pytest.fixture
def offline(monkeypatch):
    """Everything the simulator asks the network, answered here. `answers` is what Polymarket says of each market."""
    answers = {}

    async def trades(self):
        while True:
            self._on_trade(time.time(), PRICE * 1.002, 0.1)  # 0.2 % above the price to beat
            await asyncio.sleep(0.05)

    async def market(session, asset, window, start):
        slug = f"{asset}-updown-{window}-{start}"
        return MarketInfo(slug, "0x1", slug + "U", slug + "D", start, start + paper.WINDOW_S[window])

    async def book(session, token):  # still at 50/50: there is an edge on UP
        return Book.from_levels([(0.50, 500)], [(0.48, 500)])

    async def resolution(session, slug):
        return answers.get(slug)

    async def none(*a):
        return None

    monkeypatch.setattr(paper, "fetch_binance_recent", candles)
    monkeypatch.setattr(paper.BinanceFeed, "run", trades)
    monkeypatch.setattr(paper, "fetch_market", market)
    monkeypatch.setattr(paper, "fetch_book", book)
    monkeypatch.setattr(paper, "fetch_resolution", resolution)
    monkeypatch.setattr(paper, "fetch_price_to_beat", none)
    monkeypatch.setattr(paper, "ASK_EVERY_S", 0.05)
    monkeypatch.setattr(paper, "ASK_LATER_EVERY_S", 0.05)
    return answers


def simulator(model, folder, **kw):
    t = paper.PaperTrader(model, StrategyConfig(min_tau_s=0, max_tau_s=1e9), out_dir=folder, use_chainlink=False,
                          use_ws_books=False, port=None, start_balance=1000.0, **kw)
    for r in t.runners:
        r._price_to_beat = lambda start, df: (PRICE, "chainlink")
        r._spot = lambda now: (PRICE * 1.002, "chainlink")
    return t


def position(folder, slug, **changes):
    """An account that was closed with 40 $ in `slug`: 80 UP shares, already paid for."""
    a = Account.load_or_new(folder / "account.json", 1000.0)
    a.buy(40.0)
    a.hold(slug, **{"market": slug.split("-updown-")[0] + "-5m", "end": time.time() - 3600, "K": PRICE, "k_src": "chainlink",
                    "up": 80.0, "up_cost": 40.0, "dn": 0.0, "dn_cost": 0.0, "edge": 1.5, "fills": 2, **changes})
    return a


def test_closing_it_with_something_open_does_not_lose_the_money(tmp_path):
    a = position(tmp_path, "btc-updown-15m-1")
    a.buy(10.0)
    a.settle("eth-updown-5m-1", 10.0, 18.0, True, 0.5, "Polymarket", 1)   # another market ends: the account is saved
    b = Account.load_or_new(tmp_path / "account.json", 1000.0)            # closed, and opened again
    assert b.cash == 968.0 and b.open["btc-updown-15m-1"]["up_cost"] == 40.0
    b.settle("btc-updown-15m-1", 40.0, 80.0, True, 1.5, "Polymarket", 2)
    assert b.cash == 1048.0 and not b.open
    assert Account.load_or_new(tmp_path / "account.json", 1000.0, reset=True).open == {}


def test_an_account_of_an_earlier_version_still_opens(tmp_path):
    (tmp_path / "account.json").write_text(json.dumps({"start_balance": 500.0, "cash": 480.0, "created": 1.0, "settled": [],
                                                       "equity_curve": [], "something_of_a_later_one": 1}))
    a = Account.load_or_new(tmp_path / "account.json")
    assert a.cash == 480.0 and a.open == {}


@pytest.mark.parametrize("up_won, cash", [(True, 1040.0), (False, 960.0)])
def test_what_ended_while_it_was_closed_is_settled_with_the_official_result(tmp_path, offline, model, up_won, cash):
    position(tmp_path, "sol-updown-5m-1")     # and nobody follows SOL this time
    offline["sol-updown-5m-1"] = up_won
    t = simulator(model, tmp_path, markets=[("btc", "15m")])
    t.runners[0].step = lambda now, session: asyncio.sleep(0)
    assert t.equity() == 1000.0               # it counts, at its cost, from the first second
    assert [p["slug"] for p in t.snapshot()["pending"]] == ["sol-updown-5m-1"]
    asyncio.run(t.run(duration_s=2.5))
    s = t.account.settled
    assert [(x["slug"], x["pnl"], x["source"], x["fills"]) for x in s] == [("sol-updown-5m-1", cash - 1000, "Polymarket", 2)]
    assert t.account.cash == t.equity() == cash and not t.account.open and not t.pending
    assert Account.load_or_new(tmp_path / "account.json").cash == cash


def test_without_a_result_it_waits_instead_of_guessing(tmp_path, offline, model, monkeypatch):
    monkeypatch.setattr(paper, "OWN_RESULT_AFTER", 3)
    position(tmp_path, "sol-updown-5m-1")
    t = simulator(model, tmp_path, markets=[("btc", "15m")])
    t.runners[0].step = lambda now, session: asyncio.sleep(0)
    asyncio.run(t.run(duration_s=2.5))        # Polymarket has not said, and we were not listening when it ended
    assert not t.account.settled and t.equity() == 1000.0
    assert "sol-updown-5m-1" in Account.load_or_new(tmp_path / "account.json").open


def test_opened_again_within_the_window_it_goes_on_with_its_position(tmp_path, offline, model, monkeypatch):
    start = int(time.time()) - 100            # a window that does not end while this runs
    monkeypatch.setattr(paper, "window_start", lambda ts, window: start)
    t = simulator(model, tmp_path)
    asyncio.run(t.run(duration_s=1.5))
    slug, pos = t.runners[0].market.slug, t.runners[0].pos
    assert pos.up > 0 and t.account.open[slug]["up_cost"] == pytest.approx(pos.up_cost)

    again = simulator(model, tmp_path)
    r = again.runners[0]
    r.cfg.value_trades = False                # it buys nothing else: what is there is what there was
    r._price_to_beat = lambda start, df: (PRICE * 0.9, "binance_aprox")   # now it comes in the middle of the window
    asyncio.run(again.run(duration_s=1.5))
    assert r.market.slug == slug and (r.pos.up, r.pos.up_cost) == pytest.approx((pos.up, pos.up_cost))
    assert (r.K, r.k_src) == (PRICE, "chainlink")
    assert again.account.cash == pytest.approx(1000.0 - pos.up_cost)
    assert any("sigue abierta la posición de antes" in x["msg"] for x in again.log)

    offline[slug] = True                      # and at the end of the window it is settled once
    async def the_end():
        r._roll(start + 900, None)
        again.account.open[slug]["end"] = 0
        while again.pending:
            await asyncio.sleep(0.02)
    asyncio.run(the_end())
    assert again.account.cash == pytest.approx(1000.0 - pos.up_cost + pos.up) and len(again.account.settled) == 1


def test_our_own_reading_of_a_market_that_has_just_ended(tmp_path, model):
    t = paper.PaperTrader(model, StrategyConfig(), markets=[("btc", "5m")], out_dir=tmp_path, use_ws_books=False, port=None)
    r, end = t.runners[0], 1_795_800_000
    o = {"market": "btc-5m", "end": end, "K": 60000.0, "k_src": "chainlink"}
    assert t._own_result(o) == (None, None)                                 # nothing was heard
    r.binance.price, r.binance.ts = 60050.0, end + 3.0
    assert t._own_result(o) == (None, None)                                 # Binance alone cannot be compared with Chainlink's K
    r.basis = 80.0                                                          # its price less what it is usually above
    assert t._own_result(o) == (False, "estimación propia (Binance)")
    assert t._own_result({**o, "k_src": "binance_aprox"}) == (True, "estimación propia (Binance)")
    assert t._own_result({**o, "end": end - 300}) == (None, None)           # that price is of another moment
    for i in range(-70, 1):
        if not -40 < i < -20:                                               # twenty seconds without hearing it
            r.cl.ingest(end + i, 60010.0)
    assert t._own_result(o)[1] == "estimación propia (Binance)"
    for i in range(-40, -19):
        r.cl.ingest(end + i, 60010.0)
    assert t._own_result(o) == (True, "estimación propia (Chainlink)")
    assert t._own_result({**o, "market": "doge-5m"}) == (None, None)        # a coin nobody follows


def test_a_market_without_fees_costs_no_fee(tmp_path, offline, model, monkeypatch):
    async def market(session, asset, window, start):
        return MarketInfo(f"btc-updown-15m-{start}", "0x1", "U", "D", start, start + 900, fee_rate=0.05, fees_enabled=False)
    monkeypatch.setattr(paper, "fetch_market", market)
    t = simulator(model, tmp_path)
    asyncio.run(t.run(duration_s=1.5))
    fills = pd.read_csv(t.out / "fills.csv")
    assert len(fills) and (fills.fee == 0).all()


def test_a_second_simulator_says_that_there_is_one_open(tmp_path, model):
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        t = paper.PaperTrader(model, StrategyConfig(), out_dir=tmp_path, port=s.getsockname()[1])
        with pytest.raises(SystemExit, match="ocupado"):
            asyncio.run(t.run(duration_s=1))


def test_what_it_records_is_whole_once_it_ends(tmp_path, offline, model):
    import gzip
    t = simulator(model, tmp_path, record=True)
    asyncio.run(t.run(duration_s=2.5))
    t.close()
    with gzip.open(t.out / "books.jsonl.gz", "rt") as f:       # cut short, this raises an error at the end
        seconds = [json.loads(line) for line in f]
    assert len(seconds) >= 2 and seconds[-1]["S"] > 0


def test_the_demo_leaves_nothing_behind(tmp_path, monkeypatch):
    import tempfile

    from volstack.demo import run_demo
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    run_demo([("btc", "5m")], speed=600, port=None, duration_s=0.6)
    assert not list(tmp_path.iterdir())
