"""The out-of-sample check applies the edge-study rules frozen: filters, groups and windows as written."""
import importlib.util
import pathlib

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("holdout", ROOT / "scripts" / "holdout.py")
ho = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ho)


def _obs(n=400, seed=0):
    rng = np.random.default_rng(seed)
    win = rng.choice(["5m", "15m"], n)
    asset = rng.choice(["btc", "eth", "sol", "xrp"], n)
    W = np.where(win == "5m", 300, 900)
    tau = rng.uniform(61, W - 60).round()
    start = ho.VALID[0] + 900 * rng.integers(0, 200, n)
    mid = rng.uniform(0.2, 0.9, n)
    o = pd.DataFrame({"slug": [f"{a}-updown-{w}-{s}" for a, w, s in zip(asset, win, start)], "asset": asset,
                      "window": win, "start": start, "tau": tau, "mid": mid, "fee": 0.01,
                      "y": (rng.uniform(size=n) < mid).astype(float), "nu": 4.0,
                      "z_twl": rng.normal(0, 1, n), "p_model_twl": rng.uniform(0.05, 0.95, n),
                      "p_model_l": rng.uniform(0.05, 0.95, n)})
    o["group"] = o.asset + " " + o.window
    ho.add_frozen(o)
    return o


def test_frozen_scale_and_blend():
    from scipy import stats
    o = _obs()
    assert np.allclose(o.p_resc_twl, stats.t.sf(o.z_twl / 0.75, 4.0))
    lg = lambda p: np.log(np.clip(p, 1e-3, 1 - 1e-3) / (1 - np.clip(p, 1e-3, 1 - 1e-3)))  # noqa: E731
    assert np.allclose(ho.es.logit(o.p_blend_twl), 0.3 * lg(o.p_model_twl) + 0.7 * lg(o.mid), atol=1e-6)


def test_paper_rule_filters():
    o = _obs(3000)
    rule = next(r for r in ho.RULES if r[0] == "P")
    t = ho.run_rule(o, rule)
    assert len(t) > 0
    assert set(t.group) <= set(ho.PAPER_GROUPS) and "btc 15m" not in set(t.group)
    five, fifteen = t[t.window == "5m"], t[t.window == "15m"]
    assert five.tau.between(60, 240).all() and fifteen.tau.between(60, 360).all()
    assert t.ask.between(0.30, 0.85).all() and (t.edge >= 0.08 - 1e-12).all()
    assert {"start", "day", "hour"} <= set(t.columns)


def test_ranges_do_not_touch_study_or_final_days():
    assert ho.STUDY[1] <= ho.VALID[0] and ho.VALID[1] == ho.FINAL[0]
    assert ho.VALID[1] - ho.VALID[0] == 7 * 86400


def test_risk_drawdown_simple():
    t = pd.DataFrame({"start": [ho.VALID[0], ho.VALID[0] + 900, ho.VALID[0] + 1800],
                      "window": ["15m"] * 3, "pnl": [100.0, -250.0, 50.0], "stake": 100.0,
                      "day": 0})
    r = ho.risk(t, *ho.VALID)
    assert r["máx. drawdown $"] == 250.0 and r["días"] == 7 and r["peor día $"] == -100.0


@pytest.mark.parametrize("empty, enough", [(0, True), (5, True), (100, False)])
def test_archive_saves_what_expires_even_if_binance_does_not_answer(empty, enough, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(ho, "ROOT", tmp_path)
    monkeypatch.setattr(ho.es, "CACHE", ho.es.CACHE)
    monkeypatch.setattr("time.time", lambda: ho.FINAL[0] + 3 * 86400)
    asked = []

    def polymarket(t0, t1):
        asked.append((t0, t1))
        (ho.es.CACHE / "prices").mkdir(parents=True)
        for k, b in enumerate(range(t0, t1, ho.es.BLOCK)):
            (ho.es.CACHE / "prices" / f"{b}.json").write_text('{"x": []}' if k < empty else '{"x": [{"t": 1, "p": 0.5}]}')

    def binance(t0, t1):
        raise RuntimeError("HTTP 451: restricted location")

    monkeypatch.setattr(ho.es, "fetch_polymarket", polymarket)
    monkeypatch.setattr(ho.es, "fetch_binance", binance)
    if enough:
        ho.archive()
    else:                       # Polymarket answered, but with next to nothing: somebody has to know
        with pytest.raises(SystemExit, match="too many blocks are missing"):
            ho.archive()
    (t0, t1), out = asked[0], capsys.readouterr().out
    total = (t1 - t0) // ho.es.BLOCK
    assert t0 == ho.FINAL[0] and t0 < t1 <= ho.FINAL[0] + 3 * 86400
    assert f"done: {total - empty} blocks of 15 min archived out of {total}" in out and "HTTP 451" in out
    assert (tmp_path / "data" / "archive" / "prices" / f"{t0}.json").exists()
