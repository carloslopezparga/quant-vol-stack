"""End-to-end replay on synthetic files that follow the Hugging Face dataset schema."""
import gzip
import json

import numpy as np
import pandas as pd
from scipy import stats

from volstack.har import HARSpec
from volstack.model import fit_model
from volstack.replay import load_rtds, replay_day
from volstack.strategy import StrategyConfig


def _write(path, frames):
    with gzip.open(path, "wt") as f:
        for i, fr in enumerate(frames):
            f.write(json.dumps({"recv_ts": 0, "frame_i": i, "raw": json.dumps(fr)}) + "\n")


def make_day(tmp_path, seed=3):
    rng = np.random.default_rng(seed)
    T0 = 1_790_000_000 - 1_790_000_000 % 86400
    n = 86400
    sig_s = 6e-4 / np.sqrt(60)
    px = 80000 * np.exp(np.cumsum(sig_s * rng.standard_normal(n)))
    ts = T0 + np.arange(n)
    s = pd.Series(px, index=pd.to_datetime(ts, unit="s", utc=True))
    bars = s.resample("1min").ohlc()
    bars["volume"] = 1.0
    twap = pd.Series(px).rolling(60, min_periods=1).mean().values
    # RTDS frames for the last 20 minutes
    lo = n - 20 * 60
    rt = []
    for k in range(lo, n):
        t_ms = int(ts[k] * 1000)
        rt.append({"topic": "crypto_prices_chainlink", "type": "update", "timestamp": t_ms,
                   "payload": {"symbol": "btc/usd", "timestamp": t_ms, "value": float(px[k])}})
        rt.append({"topic": "crypto_prices_twap_sixty", "type": "update", "timestamp": t_ms,
                   "payload": {"symbol": "btc/usd", "timestamp": t_ms, "value": float(twap[k]), "window_s": 60}})
    _write(tmp_path / "BTC_rtds.jsonl.gz", rt)
    # CLOB: a slow market maker quoting a Gaussian with a 20-second-stale price and too-high vol
    clob = []
    starts = [int(ts[lo] // 300 * 300) + 300 * j for j in range(1, 3)]
    for j, st in enumerate(starts):
        cid, up_id, dn_id = f"0xm{j}", f"up{j}", f"dn{j}"
        K = px[st - T0]
        for t in range(st + 1, st + 300):
            stale = px[t - T0 - 20]
            tau = st + 300 - t
            p = stats.norm.sf(np.log(K / stale) / (2.0 * sig_s * np.sqrt(tau)))
            q = float(np.clip(np.round(p, 2), 0.02, 0.98))
            t_ms = t * 1000
            for a, mid in ((up_id, q), (dn_id, round(1 - q, 2))):
                clob.append({"event_type": "book", "market": cid, "asset_id": a, "timestamp": str(t_ms),
                             "bids": [{"price": f"{max(mid - 0.01, 0.01):.2f}", "size": "300"}],
                             "asks": [{"price": f"{min(mid + 0.01, 0.99):.2f}", "size": "300"}]})
            clob.append({"event_type": "price_change", "market": cid, "timestamp": str(t_ms + 500),
                         "price_changes": [{"asset_id": up_id, "price": "0.99", "size": "10", "side": "SELL"}]})
    _write(tmp_path / "BTC_clob.jsonl.gz", clob)
    return bars, starts


def test_rtds_loader(tmp_path):
    make_day(tmp_path)
    r = load_rtds(tmp_path / "BTC_rtds.jsonl.gz")
    assert {"price", "twap60"} <= set(r.columns)
    assert r.index.is_monotonic_increasing and len(r) == 20 * 60


def test_replay_end_to_end(tmp_path):
    bars, starts = make_day(tmp_path)
    model = fit_model(bars.iloc[:-30], HARSpec((1, 5, 15)), taus=tuple(range(1, 15)))
    cfg = StrategyConfig(min_edge=0.02, max_tau_s=280, max_trade_usd=20, max_market_usd=100)
    fills, settles = replay_day(tmp_path / "BTC_clob.jsonl.gz", tmp_path / "BTC_rtds.jsonl.gz",
                                bars, model, cfg, window_s=300, latency_steps=1)
    assert len(settles) >= 1 and len(fills) >= 1
    for _, s in settles.iterrows():
        f = fills[fills.market == s.market]
        assert np.isclose(f.cost.sum(), s.spent)
        payout = s.up if s.up_won else s.dn
        assert np.isclose(s.pnl, payout - s.spent)
        assert s.spent <= cfg.max_market_usd + s.matched + 1e-6


def _fit(bars):
    return fit_model(bars.iloc[:-30], HARSpec((1, 5, 15)), taus=tuple(range(1, 15)))


def _read(path):
    with gzip.open(path, "rt") as f:
        return [json.loads(json.loads(line)["raw"]) for line in f]


def test_strike_is_the_60s_twap_not_the_spot(tmp_path):
    """Polymarket's price to beat is the Chainlink 60-s average before the start."""
    bars, starts = make_day(tmp_path)
    rt = load_rtds(tmp_path / "BTC_rtds.jsonl.gz")
    cfg = StrategyConfig(min_edge=0.02, min_tau_s=20, max_tau_s=280, max_trade_usd=20, max_market_usd=100)
    _, settles = replay_day(tmp_path / "BTC_clob.jsonl.gz", tmp_path / "BTC_rtds.jsonl.gz", bars, _fit(bars), cfg)
    assert len(settles)
    for _, s in settles.iterrows():
        assert np.isclose(s.K, rt.twap60.loc[s.start]) and not np.isclose(s.K, rt.price.loc[s.start])
        assert s.settled_by == "twap" and s.up_won == (rt.twap60.loc[s.start + 300] >= s.K)


def test_labels_set_start_strike_fee_and_outcome(tmp_path):
    bars, starts = make_day(tmp_path)
    labels = {f"0xm{j}": {"up": f"up{j}", "down": f"dn{j}", "start": st, "k": 12345.0, "fee_rate": 0.02,
                          "up_won": j == 0} for j, st in enumerate(starts)}
    cfg = StrategyConfig(min_edge=0.02, min_tau_s=20, max_tau_s=280, max_trade_usd=20, max_market_usd=100)
    fills, settles = replay_day(tmp_path / "BTC_clob.jsonl.gz", tmp_path / "BTC_rtds.jsonl.gz", bars, _fit(bars), cfg,
                                labels=labels)
    assert len(settles)
    for _, s in settles.iterrows():
        lab = labels[s.market]
        assert s.start == lab["start"] and s.K == 12345.0 and s.fee_rate == 0.02
        assert s.settled_by == "oficial" and s.up_won == lab["up_won"]


def test_no_fills_while_the_clob_stream_is_silent(tmp_path):
    bars, starts = make_day(tmp_path)
    st = starts[0]
    gap = (st + 60, st + 200)
    frames = [f for f in _read(tmp_path / "BTC_clob.jsonl.gz") if not gap[0] <= int(f["timestamp"]) // 1000 < gap[1]]
    _write(tmp_path / "BTC_clob.jsonl.gz", frames)
    cfg = StrategyConfig(min_edge=0.0, min_tau_s=20, max_tau_s=280, max_trade_usd=20, max_market_usd=1000)
    fills, _ = replay_day(tmp_path / "BTC_clob.jsonl.gz", tmp_path / "BTC_rtds.jsonl.gz", bars, _fit(bars), cfg,
                          max_gap_s=3.0)
    assert len(fills)
    inside = fills[(fills.t > gap[0] + 3) & (fills.t < gap[1])]
    assert inside.empty


def test_replay_cli_uses_the_paper_entry_rules(monkeypatch):
    import volstack.__main__ as cli

    seen = {}
    monkeypatch.setattr(cli, "cmd_replay", lambda a: seen.update(vars(a)))
    monkeypatch.setattr(cli, "cmd_paper", lambda a: seen.update({"paper_" + k: v for k, v in vars(a).items()}))
    cli.main(["replay", "--hf-root", "x"])
    cli.main(["paper"])
    for k in ("min_edge", "min_price", "max_price", "scale"):
        assert seen[k] == seen["paper_" + k], k
    assert (seen["min_tau"], seen["max_tau"]) == (60.0, 240.0)  # paper's 5m window (DEFAULT_TAU)


def test_default_fee_schedule():
    from volstack.replay import default_fee_rate
    assert default_fee_rate("BTC", 1797258600) == 0.05 and default_fee_rate("ETH", 1797258600) == 0.01
    assert default_fee_rate("BTC", 1794700000) == 0.01 and default_fee_rate("BTC", 1790000000) == 0.07
