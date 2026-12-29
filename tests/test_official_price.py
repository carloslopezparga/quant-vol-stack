"""The price that settles, worked out from Binance: what is learned, what is not known yet, and when nothing is bought."""
import asyncio
import math
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import volstack.paper as paper
from volstack.feeds import AVERAGE_S, BOUNDARY_S, LAG_S, OfficialPrice, PriceSeries
from volstack.strategy import StrategyConfig

M = 1_795_800_000          # a boundary of 5 and of 15 minutes


def test_an_average_counts_each_price_for_as_long_as_it_lasted():
    s = PriceSeries()
    for t, p in ((M - 2.0, 90.0), (M + 1.2, 100.0), (M + 1.5, 110.0), (M + 0.9, 7.0), (M + 6.0, 120.0)):
        s.ingest(t, p)
    assert list(s.hist) == [(M - 2.0, 90.0), (M + 1.5, 110.0), (M + 6.0, 120.0)]         # one a second, and never backwards
    assert s.average(M, M + 10, max_gap=5) == pytest.approx((1.5 * 90 + 4.5 * 110 + 4 * 120) / 10)
    assert s.average(M, M + 10, max_gap=4) is None                                         # 4.5 s without a word
    assert s.average(M, M + 12, max_gap=5) is None                                         # nor at the end
    assert s.average(M - 3, M + 10, max_gap=9) is None                                     # it was not listening yet
    assert PriceSeries().average(M, M + 60, max_gap=9) is None


def test_the_gap_is_learned_and_taken_off():
    price, rng = OfficialPrice(), np.random.default_rng(1)
    assert not price.known(M) and price.miss is None
    for i in range(200):                              # Binance goes from 0.05 % above to 0.15 % above, little by little
        official = 60000.0 * math.exp(rng.normal(0, 1e-3))
        gap = 5e-4 + 1e-3 * i / 200 + rng.normal(0, 3e-5)
        t = M + BOUNDARY_S * i
        if price.gap is not None:
            assert price.estimate(official * math.exp(gap)) == pytest.approx(official, rel=2e-4)
        price.learn(t, official, official * math.exp(gap))
    assert price.gap == pytest.approx(1.5e-3, abs=6e-5) and 2e-5 < price.miss < 5e-5
    assert len(price.at) == len(price._ours) == price.KEEP and min(price.at) == t - BOUNDARY_S * (price.KEEP - 1)
    assert price.known(t + 3600) and not price.known(t + 3601)       # an hour without news of it and it is not known any more


def test_boundaries_that_come_late_or_were_not_heard():
    price = OfficialPrice()
    price.learn(M, 100.0, None)                       # the price to beat is known, and nothing about the gap
    assert price.at == {M: 100.0} and price.gap is None
    a, b = OfficialPrice(), OfficialPrice()
    said = [(M + 300 * i, 100.0 + i, (100.0 + i) * (1 + 1e-3 * i)) for i in range(4)]
    for x in said:
        a.learn(*x)
    for x in said[::-1]:
        b.learn(*x)
    assert a.gap == b.gap                             # whatever the order in which they are told


@pytest.fixture
def simulator(tmp_path, monkeypatch):
    now = SimpleNamespace(t=M + 5.0)
    monkeypatch.setattr(paper.time, "time", lambda: now.t)
    model = SimpleNamespace(har=SimpleNamespace(spec=SimpleNamespace(lags=(1, 5, 15))))
    t = paper.PaperTrader(model, StrategyConfig(), markets=[("btc", "5m")], out_dir=tmp_path, use_ws_books=False, port=None, strict_k=True)
    minutes = pd.to_datetime(np.arange(M - 7200, M, 60), unit="s", utc=True)
    r = t.runners[0]
    r.hist_bars = pd.DataFrame({c: 60100.0 for c in ("open", "high", "low", "close", "volume")}, index=minutes)
    for i in range(-80, 6):                           # Binance: 60100 before the start, and 60200 from there on
        t.binance["btc"].seconds.ingest(M + i, 60100.0 if i < 0 else 60200.0)
    t.binance["btc"].price, t.binance["btc"].ts = 60200.0, now.t
    return SimpleNamespace(t=t, r=r, now=now, monkeypatch=monkeypatch)


def look(s):
    """K, S and whether it would buy."""
    s.r.K, s.r.k_src = s.r._price_to_beat(M)
    S, src = s.r._spot(s.now.t)
    return s.r.K, s.r.k_src, S, src, s.r._tradeable(src, s.now.t, s.r._bars_df())


def test_nothing_is_bought_until_the_price_to_beat_is_official(simulator):
    s, price = simulator, simulator.t.official["btc"]
    assert LAG_S == 3 and AVERAGE_S == 60
    assert look(s) == (60100.0, "binance_aprox", 60200.0, "binance", (False, "esperando el precio a batir oficial"))
    price.learn(M - 300, 59940.0, 60000.0)            # Binance is 0.1 % above; the price of this start is not there yet
    assert look(s)[:4] == (60100.0, "binance_aprox", 60200.0, "binance")                  # so both are Binance's
    price.learn(M, 60040.0, s.t.heard("btc", M))
    K, k_src, S, s_src, ok = look(s)
    assert (K, k_src, s_src, ok) == (60040.0, "polymarket", "binance-ajustado", (True, ""))
    assert (S, s.r.basis) == pytest.approx((60200.0 * 60040.0 / 60100.0, 60), abs=0.5)
    assert s.r._spot(M + 3700.0) == (60200.0, "binance")                                   # an hour without an official price
    assert s.r._tradeable("binance", s.now.t, s.r._bars_df()) == (
        False, "no sé cuánto se separa Binance del precio oficial: S y K no son comparables")


def test_the_official_price_of_the_last_boundary_is_asked_for_until_it_is_there(simulator):
    s, asked, there = simulator, [], {}

    async def polymarket(session, asset, boundaries):
        asked.append((round(s.now.t - M, 1), [b - M for b in boundaries]))
        if session == "cut":
            raise TimeoutError
        return {b: there[b] for b in boundaries if b in there}
    s.monkeypatch.setattr(paper, "fetch_official_prices", polymarket)

    async def second(at, session="session"):
        s.now.t = M + at
        s.t._look_after(s.now.t, session)
        await asyncio.gather(*s.t._tasks)

    async def go():
        there.update({M - 600: 59000.0, M - 300: 59950.0})
        for at in (5, 11, 12, 13):                    # it is not there before 20 s: it does not ask at once, nor every second
            await second(at)
        assert asked == [(11.0, [0, -300, -600])] and s.t.official["btc"].at == {M - 600: 59000.0, M - 300: 59950.0}
        await second(17, "cut")                       # and a cut is only a turn less
        there[M] = 60040.0
        await second(23)
        await second(30)
        await second(200)
        assert asked[1:] == [(17.0, [0]), (23.0, [0])]
        assert s.t.official["btc"].at[M] == 60040.0 and s.t.feeds()["official"]
        s.t._look_after(s.now.t, None)                # the tests that have no network do not ask for anything
        assert not s.t._tasks
    asyncio.run(go())


def test_it_starts_knowing_the_gap(simulator):
    s = simulator
    seconds = [(M - 3000 + i + 0.999, 60060.0 + i % 2) for i in range(3000)]
    s.monkeypatch.setattr(paper, "fetch_binance_recent", lambda minutes, symbol: s.r.hist_bars)
    s.monkeypatch.setattr(paper, "fetch_binance_seconds", lambda n, symbol: seconds)

    async def polymarket(session, asset, boundaries):
        assert len(boundaries) == paper.LEARN_FROM and max(boundaries) == M
        return {b: 60000.0 for b in boundaries if b < M}             # the last one is not there yet
    s.monkeypatch.setattr(paper, "fetch_official_prices", polymarket)
    s.t.binance["btc"].seconds = PriceSeries()

    async def go():
        await s.t._warmup()
        await s.t._learn_from_the_past("session")
    asyncio.run(go())
    price = s.t.official["btc"]
    assert len(price._ours) == paper.LEARN_FROM - 1 and price.gap == pytest.approx(math.log(60060.5 / 60000.0), rel=1e-3)
    assert s.t.log[-1]["msg"] == "[btc] Binance va +0.101 % respecto al precio oficial, con un error típico de 0.000 %"


def test_without_the_seconds_it_learns_from_what_it_hears(simulator, capsys):
    s = simulator
    s.monkeypatch.setattr(paper, "fetch_binance_recent", lambda minutes, symbol: s.r.hist_bars)

    def closed(n, symbol):
        raise ConnectionError("no")
    s.monkeypatch.setattr(paper, "fetch_binance_seconds", closed)
    asyncio.run(s.t._warmup())
    assert s.r.error is None and "segundos de btc: ConnectionError: no" in capsys.readouterr().out


def test_a_small_price_is_written_with_the_figures_that_move():
    assert [paper.price(x) for x in (49140.6412, 3.12346, 0.773421)] == ["49,140.64", "3.1235", "0.77342"]
