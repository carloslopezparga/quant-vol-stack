"""Replay real Polymarket order books (Hugging Face dataset polydata5/polymarket-updown-5m-ws).

This is the test that matters: model + strategy against the books that were
actually there, with taker fees, depth, latency and our own consumption of
liquidity. The calibration backtest cannot tell you that.

Dataset layout (CC-BY-4.0, gated: accept the terms on Hugging Face first):
    data/<YYYY-MM-DD>/BTC_clob.jsonl.gz   book / price_change / last_trade_price frames
    data/<YYYY-MM-DD>/BTC_rtds.jsonl.gz   Chainlink price + 30s/60s TWAP (60s TWAP settles)
Each line: {"recv_ts":..., "raw": "<frame as received>", ...}. Frames are streamed,
never loaded whole (one BTC day is hundreds of MB gzipped).

Strike and settlement follow Polymarket: K = the Chainlink 60-s average before the
window start (`priceToBeat`), outcome = 60-s average at the end >= K. With a Gamma
labels file (scripts/gamma_labels.py) K, the window start, the Up/Down tokens, the
fee rate and the official outcome come from Polymarket itself.

Known simplifications: decisions on a 1-second grid; latency rounds up to whole
grid steps; without labels, Up/Down tokens are inferred from correlation with
Chainlink and the window start from the market's first frame (wrong by a whole
window if it traded before its open); no maker orders. No decisions or fills while
the CLOB stream is silent for more than `max_gap_s` (the book would be stale).
"""
from __future__ import annotations

import gzip
import json
from collections import defaultdict
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

from .features import minute_variance
from .model import VolStackModel
from .pricing import twap_expected_log
from .strategy import DOWN, UP, Book, LiquidityLedger, Position, StrategyConfig, decide, execute

# Polymarket taker fee rate (feeSchedule.rate) seen on Gamma for the Up/Down markets: 0.01 on every
# coin from at least 2026-11-13, BTC 0.05 from 2026-11-20 16:15 UTC. Earlier days are not known here:
# 0.07 (the old default) is assumed. Labels from Gamma override all of this per market.
FEE_KNOWN_FROM = 1794528000          # 2026-11-13 00:00 UTC
BTC_FEE_UP = 1795191300              # 2026-11-20 16:15 UTC


def default_fee_rate(coin: str, start: int) -> float:
    if start < FEE_KNOWN_FROM:
        return 0.07
    return 0.05 if coin.upper() == "BTC" and start >= BTC_FEE_UP else 0.01


# ------------------------------------------------------------------ loading
def _frames(path):
    with gzip.open(path, "rt") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            raw = rec.get("raw")
            if not raw or raw[0] not in "[{":
                continue
            try:
                yield json.loads(raw)
            except json.JSONDecodeError:
                continue


def load_rtds(path) -> pd.DataFrame:
    """Per-second Chainlink price and 60s TWAP, indexed by integer unix second."""
    rows = []
    for d in _frames(path):
        topic, payload = d.get("topic"), d.get("payload") or {}
        if topic not in ("crypto_prices_chainlink", "crypto_prices_twap_sixty"):
            continue
        items = payload.get("data") if isinstance(payload.get("data"), list) else [payload]
        for it in items:
            if it.get("value") is None:
                continue
            rows.append((topic, int(float(it["timestamp"]) // 1000), float(it["value"])))
    df = pd.DataFrame(rows, columns=["topic", "ts", "value"])
    out = df.pivot_table(index="ts", columns="topic", values="value", aggfunc="last")
    out = out.rename(columns={"crypto_prices_chainlink": "price", "crypto_prices_twap_sixty": "twap60"})
    full = pd.RangeIndex(out.index.min(), out.index.max() + 1)
    return out.reindex(full).ffill()


class Books:
    def __init__(self):
        self.bids = defaultdict(dict)
        self.asks = defaultdict(dict)
        self.market_of = {}

    def apply(self, msg):
        for m in msg if isinstance(msg, list) else [msg]:
            et = m.get("event_type")
            if et == "book":
                a = m["asset_id"]
                self.market_of[a] = m.get("market")
                self.bids[a] = {float(l["price"]): float(l["size"]) for l in m.get("bids", [])}
                self.asks[a] = {float(l["price"]): float(l["size"]) for l in m.get("asks", [])}
            elif et == "price_change":
                for c in m.get("price_changes", []):
                    a = c["asset_id"]
                    if a not in self.asks:
                        continue
                    side = self.bids[a] if c["side"] == "BUY" else self.asks[a]
                    p, s = float(c["price"]), float(c["size"])
                    if s == 0:
                        side.pop(p, None)
                    else:
                        side[p] = s

    def book(self, a, depth=15) -> Book:
        asks = sorted(self.asks[a].items())[:depth]
        bids = sorted(self.bids[a].items(), reverse=True)[:depth]
        return Book(asks=asks, bids=bids)

    def mid(self, a):
        if not self.asks[a] or not self.bids[a]:
            return None
        return (min(self.asks[a]) + max(self.bids[a])) / 2


def _msg_ts(msg) -> float | None:
    m = msg[0] if isinstance(msg, list) and msg else msg
    t = m.get("timestamp") if isinstance(m, dict) else None
    return float(t) / 1000.0 if t is not None else None


# ------------------------------------------------------------------- replay
def replay_day(clob_path, rtds_path, bars: pd.DataFrame, model: VolStackModel, cfg: StrategyConfig,
               window_s: int = 300, latency_steps: int = 1, labels: dict | None = None,
               scale: float = 1.0, max_gap_s: float = 3.0, coin: str = "BTC", fee_rate: float | None = None):
    """Returns (fills DataFrame, settlements DataFrame).

    bars: 1-min OHLC covering at least the 24h before the day (features).
    labels: optional {condition_id: {"up", "down", "start", "fee_rate", "k", "up_won"}} from Gamma
        (scripts/gamma_labels.py); any key may be missing.
    scale: multiplies the Student-t scale, as `paper --scale`.
    max_gap_s: no decisions and no fills while the CLOB stream has been silent longer than this.
    fee_rate: taker fee rate for every market; None = labels, else `default_fee_rate(coin, start)`.
    """
    rtds = load_rtds(rtds_path)
    price = rtds["price"]
    m = minute_variance(bars)
    unix_s = (bars.index - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)
    bar_pos = pd.Series(np.arange(len(bars)), index=np.asarray(unix_s, dtype=np.int64))
    books = Books()
    markets = defaultdict(lambda: {"assets": set(), "first": None})
    corr = defaultdict(list)  # asset -> [(mid, chainlink)]
    twap = rtds["twap60"] if "twap60" in rtds else None
    positions, pending, fills, k_of, cfg_of = {}, [], [], {}, {}
    ledger = LiquidityLedger()
    grid_t = last_frame = None
    lab = labels or {}

    def strike(cid, start):
        """Polymarket's price to beat: label, else Chainlink 60-s TWAP at the start, else the mean
        Chainlink price over [start - 60, start). None if the feed does not cover it."""
        k = lab.get(cid, {}).get("k")
        if k is not None:
            return float(k)
        if twap is not None and start in twap.index and np.isfinite(twap.loc[start]):
            return float(twap.loc[start])
        w = price.loc[start - 60:start - 1].dropna()
        return float(w.mean()) if len(w) >= 30 else None

    def market_cfg(cid, start):
        if cid not in cfg_of:
            r = fee_rate if fee_rate is not None else lab.get(cid, {}).get("fee_rate")
            cfg_of[cid] = replace(cfg, fee_rate=float(r if r is not None else default_fee_rate(coin, start)))
        return cfg_of[cid]

    def features_at(t):
        minute = int(t // 60 * 60) - 60  # last completed minute
        if minute not in bar_pos.index:
            return None
        return model.har.features_at(m, bars.index, np.array([bar_pos[minute]]))

    def side_tokens(cid):
        if cid in lab and lab[cid].get("up") and lab[cid].get("down"):
            return lab[cid]["up"], lab[cid]["down"]
        assets = sorted(markets[cid]["assets"])
        if len(assets) != 2:
            return None
        scores = []
        for a in assets:
            xs = corr[a][-600:]
            if len(xs) < 30:
                return None
            mids, spots = np.array(xs).T
            if np.std(mids) == 0 or np.std(spots) == 0:
                return None
            scores.append(np.corrcoef(mids, spots)[0, 1])
        up = assets[int(np.argmax(scores))]
        return up, assets[1 - assets.index(up)]

    def step(t):
        # execute orders whose latency has elapsed
        nonlocal pending
        stale = last_frame is not None and t - last_frame > max_gap_s
        still = []
        for (t_exec, cid, order, tok, mcfg) in pending:
            if t_exec <= t:
                if stale:
                    continue  # the book we would hit is not known: the order is lost, not filled
                bk = books.book(tok)
                before = ledger.effective(tok, bk, t)
                used = dict(before)
                f = execute(order, bk, mcfg, consumed=used)
                if f is not None:
                    ledger.record(tok, before, used, t)
                    positions[cid].apply(f)
                    fills.append({"t": t, "market": cid, **asdict(f)})
            else:
                still.append((t_exec, cid, order, tok, mcfg))
        pending = still
        if stale or t not in price.index or np.isnan(price.loc[t]):
            return
        S = float(price.loc[t])
        for cid, info in markets.items():
            start = lab.get(cid, {}).get("start")
            start = int(start) if start is not None else int(info["first"] // window_s * window_s)
            end = start + window_s
            if not (start < t < end):
                continue
            for a in info["assets"]:
                mid = books.mid(a)
                if mid is not None:
                    corr[a].append((mid, S))
            if cid not in k_of:
                k = strike(cid, start)
                if k is None:
                    continue
                k_of[cid] = (k, start, end)
            K = k_of[cid][0]
            mcfg = market_cfg(cid, start)
            toks = side_tokens(cid)
            X = features_at(t)
            if toks is None or X is None:
                continue
            up_tok, dn_tok = toks
            tau = end - t
            center = None
            if tau < model.twap_s:
                avg = float(price.loc[end - model.twap_s:t].mean())
                center = twap_expected_log(S, tau, model.twap_s, avg)
            p = float(model.prob_up(np.array([S]), np.array([K]), X, np.array([float(tau)]),
                                    log_center=center, scale=scale)[0])
            pos = positions.setdefault(cid, Position())
            for o in decide(p, books.book(up_tok), books.book(dn_tok), pos, tau, t, mcfg):
                if o.reason == "value":
                    pos.last_value_ts = t
                pending.append((t + latency_steps, cid, o, up_tok if o.side == UP else dn_tok, mcfg))

    for msg in _frames(clob_path):
        ts = _msg_ts(msg)
        if ts is not None:
            sec = int(ts)
            if grid_t is None:
                grid_t = sec
            while grid_t < sec:  # advance the decision grid up to this message
                step(grid_t)
                grid_t += 1
            last_frame = sec if last_frame is None else max(last_frame, sec)
        books.apply(msg)
        for mm in msg if isinstance(msg, list) else [msg]:
            if isinstance(mm, dict) and mm.get("market") and mm.get("asset_id"):
                info = markets[mm["market"]]
                info["assets"].add(mm["asset_id"])
                if info["first"] is None and ts is not None:
                    info["first"] = ts

    # settle: official outcome if the labels have it, else the Chainlink 60-s TWAP at the end vs K.
    # A market the feed does not reach to its end is reported as unsettled (pnl NaN), not dropped.
    rows = []
    for cid, pos in positions.items():
        if cid not in k_of or pos.spent == 0:
            continue
        K, start, end = k_of[cid]
        off = lab.get(cid, {}).get("up_won")
        tw_end = float(twap.loc[end]) if twap is not None and end in twap.index and np.isfinite(twap.loc[end]) else None
        if off is not None:
            up_won, src = bool(off), "oficial"
        elif tw_end is not None:
            up_won, src = tw_end >= K, "twap"
        else:
            up_won, src = None, "sin liquidar"
        rows.append({"market": cid, "start": start, "K": K, "settle_twap": tw_end, "up_won": up_won,
                     "settled_by": src, "fee_rate": cfg_of[cid].fee_rate if cid in cfg_of else None,
                     "up": pos.up, "dn": pos.dn, "matched": pos.matched, "spent": pos.spent,
                     "pnl": pos.pnl(up_won) if up_won is not None else np.nan})
    return pd.DataFrame(fills), pd.DataFrame(rows)


def load_labels(path) -> dict:
    """Labels written by scripts/gamma_labels.py (JSON, optionally gzipped): {condition_id: {...}}."""
    path = Path(path)
    op = gzip.open if path.suffix == ".gz" else open
    with op(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def replay_dir(root, bars: pd.DataFrame, model: VolStackModel, cfg: StrategyConfig, coin="BTC",
               days: list[str] | None = None, **kw):
    root = Path(root)
    all_f, all_s = [], []
    for d in sorted(p for p in (root / "data").iterdir() if p.is_dir()):
        if days and d.name not in days:
            continue
        c, r = d / f"{coin}_clob.jsonl.gz", d / f"{coin}_rtds.jsonl.gz"
        if not (c.exists() and r.exists()):
            continue
        f, s = replay_day(c, r, bars, model, cfg, coin=coin, **kw)
        f["day"], s["day"] = d.name, d.name
        all_f.append(f)
        all_s.append(s)
        print(f"[replay] {d.name}: {len(s)} markets traded, pnl ${s['pnl'].sum() if len(s) else 0:+.2f}")
    return (pd.concat(all_f, ignore_index=True) if all_f else pd.DataFrame(),
            pd.concat(all_s, ignore_index=True) if all_s else pd.DataFrame())
