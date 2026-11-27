import numpy as np
import pandas as pd
import pytest

from volstack.fees import all_in_cost, taker_fee_per_share
from volstack.features import cumsum0, lag_lnrates, minute_variance
from volstack.har import HARModel, HARSpec
from volstack.model import fit_model
from volstack.polymarket import market_slug, parse_market, window_start
from volstack.pricing import fit_t, p_up, twap_effective_variance
from volstack.strategy import DOWN, UP, Book, Position, StrategyConfig, decide, execute


def synthetic_bars(n=60 * 24 * 40, seed=0):
    """Log-vol AR(1) at several speeds + Student-t shocks, 1-min OHLC built from 1-s paths."""
    rng = np.random.default_rng(seed)
    lv = np.zeros(n)
    fast = slow = 0.0
    for i in range(n):
        fast = 0.9 * fast + 0.25 * rng.standard_normal()
        slow = 0.999 * slow + 0.02 * rng.standard_normal()
        lv[i] = fast + slow
    sig = 6e-4 * np.exp(lv)  # per-minute vol
    sub = 10
    shocks = rng.standard_t(5, size=(n, sub)) / np.sqrt(5 / 3) * (sig[:, None] / np.sqrt(sub))
    paths = 60000 * np.exp(np.cumsum(shocks.ravel())).reshape(n, sub)
    prev = np.concatenate([[60000], paths[:-1, -1]])
    o = prev
    h = np.maximum(paths.max(1), o)
    l = np.minimum(paths.min(1), o)
    c = paths[:, -1]
    idx = pd.date_range("2025-01-01", periods=n, freq="1min", tz="UTC")
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "volume": 1.0}, index=idx)


def test_fee_formula_matches_docs():
    # docs: 100 shares at 0.50, crypto rate 0.07 -> $1.75
    assert 100 * taker_fee_per_share(0.5) == pytest.approx(1.75)
    assert 100 * taker_fee_per_share(0.3) == pytest.approx(1.47)
    assert all_in_cost(0.57) == pytest.approx(0.57 + 0.07 * 0.57 * 0.43)


def test_p_up_basic_properties():
    v = 1e-6
    assert p_up(100.0, 100.0, v, 4.0) == pytest.approx(0.5)
    assert p_up(101.0, 100.0, v, 4.0) > 0.5 > p_up(99.0, 100.0, v, 4.0)
    # large nu -> Gaussian
    from scipy import stats
    g = stats.norm.sf(np.log(100.2 / 100.0) / np.sqrt(v))
    assert p_up(100.0, 100.2, v, 1e6) == pytest.approx(g, abs=1e-4)
    # more variance pulls toward 0.5
    assert p_up(100.3, 100.0, 4 * v, 4.0) < p_up(100.3, 100.0, v, 4.0)


def test_twap_variance_continuous_and_smaller():
    r = 1e-9
    assert twap_effective_variance(r, 60.0, 60.0) == pytest.approx(r * 20.0)
    assert twap_effective_variance(r, 60.0 - 1e-9, 60.0) == pytest.approx(r * 20.0, rel=1e-6)
    assert twap_effective_variance(r, 300.0, 60.0) < r * 300.0


def test_fit_t_recovers_nu_and_scale():
    rng = np.random.default_rng(1)
    nu, c = 4.0, 1.5
    z = c * rng.standard_t(nu, 200_000) / np.sqrt(nu / (nu - 2))
    nu_h, c_h = fit_t(z)
    assert nu_h == pytest.approx(nu, rel=0.1)
    assert c_h == pytest.approx(c, rel=0.03)


def test_lag_lnrates_window_sums():
    m = np.arange(1, 11, dtype=float)
    C = cumsum0(m)
    out = lag_lnrates(C, np.array([9]), (1, 5))
    assert np.exp(out[1][0]) == pytest.approx(10.0)
    assert np.exp(out[5][0]) == pytest.approx((6 + 7 + 8 + 9 + 10) / 5)


def test_har_learns_persistence_and_model_is_calibrated():
    df = synthetic_bars()
    m = minute_variance(df)
    har = HARModel.fit(m, df.index, HARSpec((1, 5, 15)), taus=[1, 5, 14])
    for tau in (1, 5, 14):
        b = har.coefs[tau]
        assert sum(b[1:]) > 0.5  # volatility is persistent in the simulation
        assert har.r2[tau] > 0.2
    split = int(len(df) * 0.7)
    model = fit_model(df, HARSpec((1, 5, 15)), train_end=split, taus=tuple(range(1, 15)), m=m)
    # out-of-sample: decisions every 3 minutes, 15m windows
    i = np.arange(split + 20, len(df) - 20, 3)
    tau = 1 + (i % 14)
    X = model.har.features_at(m, df.index, i)
    S = df["close"].values[i]
    K = S * np.exp(np.random.default_rng(2).normal(0, 6e-4, len(i)))
    settle = ((df.open + df.high + df.low + df.close) / 4).values[i + tau]
    y = (settle >= K).astype(float)
    p = model.prob_up(S, K, X, tau * 60.0)
    # reliability: within each probability decile the hit rate is close to the forecast
    bins = np.clip((p * 10).astype(int), 0, 9)
    for k in range(10):
        sel = bins == k
        if sel.sum() > 400:
            assert abs(y[sel].mean() - p[sel].mean()) < 0.05


def test_strategy_value_and_pair_lock():
    cfg = StrategyConfig(min_edge=0.03, bankroll=1000, kelly_fraction=0.5, max_trade_usd=100)
    up = Book.from_levels([(0.50, 100), (0.55, 100), (0.70, 1000)])
    dn = Book.from_levels([(0.52, 100)])
    pos = Position()
    orders = decide(0.62, up, dn, pos, tau_s=300, now=0, cfg=cfg)
    assert len(orders) == 1 and orders[0].side == UP and orders[0].reason == "value"
    f = execute(orders[0], up, cfg)
    assert f is not None and f.avg_price < 0.62 - 0.03
    assert f.cost <= 100 + 1e-9
    pos.apply(f)
    # now DOWN gets cheap: avg_up + ask_dn + fee <= 0.99 -> lock
    dn2 = Book.from_levels([(0.40, 1000)])
    o2 = decide(0.62, up, dn2, pos, tau_s=200, now=10, cfg=cfg)
    assert o2 and o2[0].reason == "pair_lock" and o2[0].side == DOWN
    f2 = execute(o2[0], dn2, cfg)
    pos.apply(f2)
    assert pos.dn == pytest.approx(pos.up)
    # locked: same pnl whatever happens, and positive
    assert pos.pnl(True) == pytest.approx(pos.pnl(False))
    assert pos.pnl(True) > 0


def test_execute_respects_limit_and_consumption():
    cfg = StrategyConfig()
    from volstack.strategy import Order
    book = Book.from_levels([(0.40, 50), (0.45, 50), (0.60, 50)])
    o = Order(UP, limit=0.45, max_shares=1e9, max_usd=1e9, reason="value", model_value=0.6, edge_at_decision=0.1)
    used = {}
    f = execute(o, book, cfg, consumed=used)
    assert f.shares == pytest.approx(100)
    assert execute(o, book, cfg, consumed=used) is None  # liquidity already taken


def test_no_trade_outside_tau_or_without_edge():
    cfg = StrategyConfig()
    up = Book.from_levels([(0.50, 100)])
    dn = Book.from_levels([(0.50, 100)])
    assert decide(0.52, up, dn, Position(), 300, 0, cfg) == []  # edge < fee + 3c
    assert decide(0.90, up, dn, Position(), 5, 0, cfg) == []    # too close to settlement


def test_polymarket_slug_and_parse():
    assert window_start(1795757123.4, "15m") == 1795756500
    assert market_slug("BTC", "15m", 1795756500) == "btc-updown-15m-1795756500"
    m = {"conditionId": "0xabc", "outcomes": '["Up", "Down"]', "clobTokenIds": '["111", "222"]',
         "question": "Bitcoin Up or Down", "feesEnabled": True, "feeSchedule": {"rate": 0.07, "exponent": 1}}
    info = parse_market(m, "btc-updown-15m-1795756500", "15m")
    assert (info.up_token, info.down_token, info.end_ts) == ("111", "222", 1795756500 + 900)
    m2 = dict(m, outcomes='["Down", "Up"]')
    assert parse_market(m2, "btc-updown-15m-1795756500", "15m").up_token == "222"


def test_account_persists_and_settles(tmp_path):
    from volstack.account import Account
    a = Account.load_or_new(tmp_path / "acc.json", 1000.0)
    a.buy(60.0)
    pnl = a.settle("btc-updown-15m-1", spent=60.0, payout=100.0, up_won=True, expected_edge=5.0,
                   source="test", fills=2)
    assert pnl == 40.0 and a.cash == 1040.0
    b = Account.load_or_new(tmp_path / "acc.json", 1000.0)  # reloads the same fake account
    assert b.cash == 1040.0 and b.stats()["markets"] == 1 and b.stats()["wins"] == 1
    c = Account.load_or_new(tmp_path / "acc.json", 250.0, reset=True)
    assert c.cash == 250.0 and c.settled == []


def test_decide_never_spends_more_than_cash():
    cfg = StrategyConfig(bankroll=1000, kelly_fraction=1.0, max_trade_usd=500, max_market_usd=500)
    up = Book.from_levels([(0.40, 10_000)])
    dn = Book.from_levels([(0.60, 10_000)])
    orders = decide(0.70, up, dn, Position(), 300, 0, cfg, cash=12.0)
    f = execute(orders[0], up, cfg)
    assert f.cost <= 12.0 + 1e-9
    assert decide(0.70, up, dn, Position(), 300, 0, cfg, cash=0.0) == []
