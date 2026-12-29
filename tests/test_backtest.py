"""The backtest may not see the future: without that, none of its figures would be worth reading."""
import numpy as np
import pandas as pd
import pytest

from volstack import backtest as bt
from volstack.__main__ import main
from volstack.model import fit_model

FIRST = "2026-02-01"
NOW = pd.Timestamp("2026-02-04 10:07", tz="UTC")          # in the middle of a window of the month that is tested


def candles(start="2026-01-20", end="2026-02-06", seed=3):
    """Made-up minutes with volatility that comes in clusters, as in the real ones."""
    index = pd.date_range(start, end, freq="1min", tz="UTC", inclusive="left")
    rng = np.random.default_rng(seed)
    n = len(index)
    vol = 4e-4 * np.exp(0.6 * np.sin(np.arange(n) / 400) + 0.3 * np.repeat(rng.standard_normal(n // 60 + 1), 60)[:n])
    close = 60000 * np.exp(np.cumsum(vol * rng.standard_normal(n)))
    open_ = np.r_[close[0], close[:-1]]
    up, down = np.exp(np.abs(vol * rng.standard_normal(n)) / 2), np.exp(-np.abs(vol * rng.standard_normal(n)) / 2)
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * up, "low": np.minimum(open_, close) * down,
                         "close": close, "volume": 1.0}, index=index)


def with_another_future(df, now):
    """The same past, and from `now` on the prices of another world."""
    other = candles(seed=99).reindex(df.index)
    out = df.copy()
    later = out.index > now
    out[later] = (other * 1.3)[later]
    return out


@pytest.fixture(scope="module")
def real():
    return candles()


@pytest.fixture(scope="module")
def result(real):
    return bt.run(real, first_test=FIRST, verbose=False)


def test_a_decision_does_not_change_with_what_comes_later(real, result):
    other = bt.run(with_another_future(real, NOW), first_test=FIRST, verbose=False)
    a, b = result.rows, other.rows
    past = a.time <= NOW
    assert past.sum() > 1000 and (~past).sum() > 1000
    decided = ["time", "window", "tau", "S", "K", *bt.MODEL_COLS]
    pd.testing.assert_frame_equal(a.loc[past, decided], b.loc[past, decided], check_exact=True)
    assert (a.loc[~past, "ext_HAR_t"] != b.loc[~past, "ext_HAR_t"]).mean() > 0.9   # and the future was another one


def test_each_month_is_decided_with_what_was_fitted_before_it(real, result):
    another = with_another_future(real, pd.Timestamp(FIRST, tz="UTC") - pd.Timedelta(minutes=1))
    assert bt.run(another, first_test=FIRST, verbose=False).fits == result.fits


def test_the_model_is_fitted_with_nothing_from_after_its_cut(real):
    cut = 9000
    spec = bt.SPECS["tweet_HAR_t"]
    a = fit_model(real, spec, train_end=cut, taus=(1, 5, 14))
    b = fit_model(with_another_future(real, real.index[cut - 1]), spec, train_end=cut, taus=(1, 5, 14))
    assert a.to_dict() == b.to_dict()
    assert a.to_dict() != fit_model(real, spec, train_end=cut + 2000, taus=(1, 5, 14)).to_dict()


def test_every_decision_is_of_a_window_that_has_begun_and_not_ended(result):
    r = result.rows
    start = r.time.dt.floor("15min").where(r.window == 15, r.time.dt.floor("5min"))
    done = (r.time - start) // pd.Timedelta(minutes=1) + 1               # minutes already closed when it decides
    assert ((done + r.tau) == r.window).all() and r.tau.min() == 1 and done.min() == 1
    assert not r.duplicated(["time", "window"]).any()


def test_the_yardstick_against_a_simpler_market():
    rows = pd.DataFrame({"time": pd.date_range("2026-01-01", periods=4, freq="1min", tz="UTC"), "window": 15, "tau": 5,
                         "y": [1.0, 0.0, 1.0, 1.0], "model": [0.70, 0.70, 0.30, 0.53], "market": 0.50})
    h = bt.hypothetical_vs_market(rows, "model", "market", min_edge=0.03, spread=0.02, fee_rate=0.07)
    cost = 0.51 + 0.07 * 0.51 * 0.49
    assert list(h.traded) == [True, True, True, False]                   # the last one does not pay for the spread and the fee
    assert h.pnl.tolist() == pytest.approx([1 - cost, -cost, -cost, 0.0])  # bought Up and won, Up and lost, Down and lost
    assert h.edge[:3].tolist() == pytest.approx([0.70 - cost] * 3)


def test_the_scores_are_the_ones_of_the_formula():
    y, p = np.array([1.0, 0.0]), np.array([0.8, 0.4])
    assert bt.logloss(y, p) == pytest.approx(-(np.log(0.8) + np.log(0.6)) / 2)
    assert bt.brier(y, p) == pytest.approx((0.04 + 0.16) / 2)


def test_from_the_file_to_the_report(real, tmp_path, capsys):
    """The two commands of the README that nobody runs in the tests otherwise: `fit` and `backtest`."""
    csv, saved, page = tmp_path / "bars.csv", tmp_path / "backtest.pkl", tmp_path / "out" / "report.html"
    real.assign(timestamp=real.index.as_unit("s").asi8).drop(real.index[5000]).to_csv(csv, index=False)   # and a minute is missing
    main(["fit", "--spec", "tweet_HAR_t", "--bitstamp", str(csv), "--out", str(tmp_path / "models" / "m.json")])
    assert "HAR(1,5,15), data 2026-01-20 00:00:00+00:00 -> 2026-02-05 23:59:00+00:00" in capsys.readouterr().out
    order = ["backtest", "--bitstamp", str(csv), "--first-test", FIRST, "--cached", str(saved), "--report", str(page)]
    main(order)
    first = capsys.readouterr().out
    main(order)
    again = capsys.readouterr().out
    assert "saved result" in again and "saved result" not in first       # it says that it has not computed it again
    table = [line for line in first.splitlines() if line.lstrip().startswith(("5m", "15m"))]
    assert len(table) == 10 and table == [line for line in again.splitlines() if line.lstrip().startswith(("5m", "15m"))]
    html = page.read_text(encoding="utf-8")
    assert html.count("<img ") == 5 and "01 Feb 2026 → 05 Feb 2026" in html
    for line in table:                                                   # every score of the table is in the page
        assert f"<td>{float(line.split()[3]):.4f}</td>" in html
