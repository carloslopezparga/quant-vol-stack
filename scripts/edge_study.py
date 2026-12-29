"""Edge study: model vs Polymarket price vs outcome on crypto Up/Down markets.

Read-only public endpoints only (Gamma, CLOB price history, Binance klines). Raw
downloads are cached under data/edge_cache/ (gitignored). Nothing here signs or
sends orders.

    .venv/Scripts/python.exe -X utf8 scripts/edge_study.py fetch --days 14
    .venv/Scripts/python.exe -X utf8 scripts/edge_study.py analyze
    .venv/Scripts/python.exe -X utf8 scripts/edge_study.py all --days 14

Data used
---------
* Gamma  GET /events?slug=..&slug=..   (batched, 80 slugs per call): outcome,
  clobTokenIds, feeSchedule, volumeNum, eventMetadata.priceToBeat / finalPrice.
* CLOB   POST /batch-prices-history    (max 20 tokens per call, fidelity=1):
  ~1 midpoint sample per minute per token, also for closed markets.
* Binance GET /api/v3/klines 1m (HAR features, K = 1m open at window start) and
  1s (S at the exact second of each Polymarket price sample).

Findings that shape the design: priceToBeat / finalPrice are ~60-s averages (Binance mean over
[t-64, t-4) tracks them to ~0.4 bp), and prices-history timestamps run ~10 s late versus the live
book, so the "S-10s" variants are the information-matched comparison. Hand-written conclusions in
reports/edge_study.md (between the CONCLUSIONES markers) survive re-runs.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CACHE = ROOT / "data" / "edge_cache"
REPORT = ROOT / "reports" / "edge_study.md"
CSV_DIR = ROOT / "reports" / "edge_study"

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
# CLOB /prices-history and /batch-prices-history were retired (HTTP 410, Dec 2026). The replacement
# keeps 1-minute buckets for only ~7 days (5-minute ones for ~60): fetch within the week.
PRICES_V2 = "https://data-api.polymarket.com/v2/prices-history"
PRICE_BUCKET = 60  # seconds per price-history bucket
# api.binance.com answers 451 from some regions (e.g. US cloud servers); the public mirror
# data-api.binance.vision serves the same market data: VOLSTACK_BINANCE_KLINES=https://data-api.binance.vision/api/v3/klines
BINANCE = os.environ.get("VOLSTACK_BINANCE_KLINES", "https://api.binance.com/api/v3/klines")

ASSETS = ["btc", "eth", "sol", "xrp"]
WINDOWS = {"15m": 900, "5m": 300}
BLOCK = 900  # one 15m window = three 5m windows
DAY = 86400
WARMUP_DAYS = 2  # HAR uses lags up to 1440 min

# --------------------------------------------------------------------------- http
_local = threading.local()


def _session() -> requests.Session:
    s = getattr(_local, "s", None)
    if s is None:
        s = requests.Session()
        s.headers["User-Agent"] = "edge-study/0.1 (read-only research)"
        _local.s = s
    return s


def http(method: str, url: str, *, params=None, body=None, tries: int = 7, pause: float = 0.12):
    last = None
    for k in range(tries):
        try:
            r = _session().request(method, url, params=params, json=body, timeout=30)
            if r.status_code == 200:
                time.sleep(pause)
                return r.json()
            last = f"HTTP {r.status_code}: {r.text[:200]}"
            if r.status_code in (418, 429) or r.status_code >= 500:
                wait = float(r.headers.get("Retry-After", 2 ** k))
                print(f"  [{r.status_code}] backing off {wait:.0f}s ({url})", flush=True)
                time.sleep(min(max(wait, 1.0), 120.0))
                continue
            raise RuntimeError(last)
        except (requests.ConnectionError, requests.Timeout) as e:
            last = repr(e)
            time.sleep(2 ** k)
    raise RuntimeError(f"giving up on {url}: {last}")


def _maybe_json(x):
    if isinstance(x, str):
        try:
            return json.loads(x)
        except json.JSONDecodeError:
            return x
    return x


# --------------------------------------------------------------------------- range
def get_range(days: int | None = None) -> tuple[int, int]:
    """[t_start, t_end) of 15m blocks. Fixed at first fetch so re-runs reuse the cache."""
    path = CACHE / "range.json"
    if path.exists() and days is None:
        d = json.loads(path.read_text())
        return d["t_start"], d["t_end"]
    days = 14 if days is None else days
    t_end = int((time.time() - 1800) // BLOCK * BLOCK)  # last block closed >= 15 min ago
    t_start = t_end - days * DAY
    if path.exists():
        d = json.loads(path.read_text())
        if d.get("days") == days:
            return d["t_start"], d["t_end"]
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"t_start": t_start, "t_end": t_end, "days": days}))
    return t_start, t_end


def slugs_for_block(b: int) -> list[str]:
    out = []
    for a in ASSETS:
        out.append(f"{a}-updown-15m-{b}")
        out += [f"{a}-updown-5m-{b + 300 * j}" for j in range(3)]
    return out


# --------------------------------------------------------------------------- polymarket
def _trim_event(e: dict) -> dict:
    m = (e.get("markets") or [{}])[0]
    keep = ("outcomes", "outcomePrices", "clobTokenIds", "feeSchedule", "volumeNum", "closed",
            "umaResolutionStatus", "feesEnabled", "conditionId")
    return {"slug": e.get("slug"), "eventMetadata": e.get("eventMetadata"),
            "market": {k: m.get(k) for k in keep}}


def fetch_events_chunk(blocks: list[int]) -> Path:
    path = CACHE / "events" / f"{blocks[0]}_{len(blocks)}.json"
    if path.exists():
        return path
    slugs = [s for b in blocks for s in slugs_for_block(b)]
    ev = http("GET", f"{GAMMA}/events", params=[("slug", s) for s in slugs] + [("limit", 200)])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([_trim_event(e) for e in ev]))
    return path


def load_events() -> dict:
    out = {}
    for p in sorted((CACHE / "events").glob("*.json")):
        for e in json.loads(p.read_text()):
            out[e["slug"]] = e
    return out


def up_token(e: dict) -> str | None:
    m = e["market"]
    outs = [str(o).lower() for o in (_maybe_json(m.get("outcomes")) or [])]
    toks = [str(t) for t in (_maybe_json(m.get("clobTokenIds")) or [])]
    if "up" not in outs or len(toks) != len(outs):
        return None
    return toks[outs.index("up")]


def fetch_prices_block(b: int, tokens: list[str]) -> Path:
    """1-minute price history of every Up token of block b, cached as {token: [{"t", "p"}, ...]}.

    v2 buckets are stamped at the bucket start (t = b + 60k); `resolution_seconds` 0 marks the
    exact settlement tick, which is dropped. The time alignment of the bucket price is measured
    (not assumed) by the S-offset table of the analysis."""
    path = CACHE / "prices" / f"{b}.json"
    if path.exists():
        return path
    hist = {}
    for tok in tokens:
        res = http("GET", PRICES_V2, params={"token_id": tok, "start": b, "end": b + BLOCK, "bucket_seconds": PRICE_BUCKET},
                   pause=0.05)
        hist[tok] = [{"t": int(x["timestamp"]), "p": float(x["price"])} for x in (res.get("data") or [])
                     if x.get("resolution_seconds")]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(hist))
    return path


def fetch_polymarket(t_start: int, t_end: int, workers: int = 6):
    blocks = list(range(t_start, t_end, BLOCK))
    chunks = [blocks[i:i + 5] for i in range(0, len(blocks), 5)]
    print(f"[pm] events: {len(chunks)} calls", flush=True)
    with ThreadPoolExecutor(workers) as ex:
        for i, f in enumerate(as_completed([ex.submit(fetch_events_chunk, c) for c in chunks])):
            f.result()
            if i % 50 == 0:
                print(f"[pm] events {i}/{len(chunks)}", flush=True)
    ev = load_events()
    todo = []
    for b in blocks:
        toks = [up_token(ev[s]) for s in slugs_for_block(b) if s in ev]
        todo.append((b, [t for t in toks if t]))
    print(f"[pm] price history: {len(todo)} blocks", flush=True)
    with ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(fetch_prices_block, b, t) for b, t in todo]
        for i, f in enumerate(as_completed(futs)):
            f.result()
            if i % 100 == 0:
                print(f"[pm] prices {i}/{len(futs)}", flush=True)
    print("[pm] done", flush=True)


# --------------------------------------------------------------------------- binance
def _klines(symbol: str, interval: str, t0: int, t1: int, step_s: int) -> list:
    rows, t = [], t0
    while t < t1:
        part = http("GET", BINANCE, params={"symbol": symbol, "interval": interval, "startTime": t * 1000,
                                            "endTime": t1 * 1000 - 1, "limit": 1000}, pause=0.1)
        if not part:
            t += 1000 * step_s
            continue
        rows += part
        t = int(part[-1][0] // 1000) + step_s
    return rows


def fetch_1m_day(symbol: str, day: int, end: int) -> Path:
    path = CACHE / "binance1m" / f"{symbol}_{day}_{end}.npz"
    if path.exists():
        return path
    rows = _klines(symbol, "1m", day, end, 60)
    a = np.array([[r[0] // 1000, *map(float, r[1:6])] for r in rows]) if rows else np.zeros((0, 6))
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, a=a)
    return path


def fetch_1s_day(symbol: str, day: int, end: int) -> Path:
    path = CACHE / "binance1s" / f"{symbol}_{day}_{end}.npz"
    if path.exists():
        return path
    rows = _klines(symbol, "1s", day, end, 1)
    close = np.full(end - day, np.nan)
    for r in rows:
        i = r[0] // 1000 - day
        if 0 <= i < len(close):
            close[i] = float(r[4])
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, close=close)
    return path


def _days(t0: int, t1: int):
    d = t0 // DAY * DAY
    while d < t1:
        yield d, min(d + DAY, t1)
        d += DAY


def fetch_binance(t_start: int, t_end: int, workers: int = 4):
    tasks = []
    for a in ASSETS:
        sym = f"{a.upper()}USDT"
        tasks += [(fetch_1m_day, sym, d, e) for d, e in _days(t_start - WARMUP_DAYS * DAY, t_end + 60)]
        tasks += [(fetch_1s_day, sym, d, e) for d, e in _days(t_start, t_end + 60)]
    print(f"[bn] {len(tasks)} day-files", flush=True)
    with ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(fn, s, d, e) for fn, s, d, e in tasks]
        for i, f in enumerate(as_completed(futs)):
            f.result()
            if i % 10 == 0:
                print(f"[bn] {i}/{len(futs)}", flush=True)
    print("[bn] done", flush=True)


def load_1m(asset: str, t0: int, t1: int) -> pd.DataFrame:
    sym = f"{asset.upper()}USDT"
    parts = [np.load(fetch_1m_day(sym, d, e))["a"] for d, e in _days(t0, t1)]
    a = np.vstack([p for p in parts if len(p)])
    df = pd.DataFrame(a[:, 1:], columns=["open", "high", "low", "close", "volume"],
                      index=pd.to_datetime(a[:, 0].astype(np.int64), unit="s", utc=True))
    df = df[~df.index.duplicated(keep="last")].sort_index()
    full = pd.date_range(df.index[0], df.index[-1], freq="1min", tz="UTC")
    df = df.reindex(full)
    df["close"] = df["close"].ffill()
    for c in ("open", "high", "low"):
        df[c] = df[c].fillna(df["close"])
    df["volume"] = df["volume"].fillna(0.0)
    return df


def load_1s(asset: str, t0: int, t1: int) -> tuple[int, np.ndarray]:
    sym = f"{asset.upper()}USDT"
    spans = list(_days(t0, t1))
    close = np.concatenate([np.load(fetch_1s_day(sym, d, e))["close"] for d, e in spans])
    close = pd.Series(close).ffill().bfill().values
    return spans[0][0], close


# --------------------------------------------------------------------------- dataset
# priceToBeat / finalPrice behave like a 60-s average of the price, with Chainlink ~4 s behind
# Binance: the Binance mean over [t-64, t-4) tracks priceToBeat to ~0.4 bp (spot at t: ~7 bp).
TW_LEN, TW_LAG = 60, 4
# The recorded Polymarket mid lines up best with Binance ~10 s *before* its timestamp (max correlation),
# so S(t) gives the model fresher information than the mid it is compared with. The "S-10s" variant
# uses S(t - 10 s) as a conservative, information-matched comparison.
S_LAG = 10


def _outcome(e: dict) -> float:
    m = e["market"]
    outs = [str(o).lower() for o in (_maybe_json(m.get("outcomes")) or [])]
    prices = [float(p) for p in (_maybe_json(m.get("outcomePrices")) or [])]
    if not m.get("closed") or "up" not in outs or len(prices) != len(outs):
        return np.nan
    p = prices[outs.index("up")]
    return 1.0 if p >= 0.99 else 0.0 if p <= 0.01 else np.nan


def build_dataset(t_start: int, t_end: int, offsets=(-10, -5, 5), t_shift: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One row per (market, minute) price sample with 60 s < tau <= W - 60 s.

    t_shift (s) is added to every price timestamp before use: the time at which the sample is taken
    to be seen. With S_LAG it sets the information-matched S = S(t + t_shift - S_LAG)."""
    from scipy import stats

    from volstack.features import minute_variance
    from volstack.model import VolStackModel

    model = VolStackModel.load(ROOT / "models" / "model.json")
    ev = load_events()
    prices = {}
    for b in range(t_start, t_end, BLOCK):
        p = CACHE / "prices" / f"{b}.json"
        if p.exists():
            prices[b] = json.loads(p.read_text())
    markets, frames = [], []
    for asset in ASSETS:
        df = load_1m(asset, t_start - WARMUP_DAYS * DAY, t_end + 60)
        base1m = int(df.index[0].timestamp())
        base1s, c1s = load_1s(asset, t_start, t_end + 60)
        m = minute_variance(df)
        opens = df["open"].values

        def tw(t, c1s=c1s, base1s=base1s):  # Binance proxy of the Chainlink 60-s average ending at t
            return float(np.mean(c1s[t - TW_LEN - TW_LAG - base1s:t - TW_LAG - base1s]))

        rows = []
        for win, W in WINDOWS.items():
            for st in range(t_start, t_end, W):
                slug = f"{asset}-updown-{win}-{st}"
                e = ev.get(slug)
                if e is None:
                    continue
                meta = e.get("eventMetadata") or {}
                fs = _maybe_json(e["market"].get("feeSchedule")) or {}
                fee = float(fs.get("rate", 0.0)) if e["market"].get("feesEnabled", True) else 0.0
                y = _outcome(e)
                k_b = float(opens[(st - base1m) // 60])
                k_tw = tw(st)
                markets.append({"slug": slug, "asset": asset, "window": win, "start": st, "up_won": y,
                                "fee": fee, "volume": float(e["market"].get("volumeNum") or 0.0),
                                "ptb": meta.get("priceToBeat"), "final": meta.get("finalPrice"),
                                "k_b": k_b, "k_spot": float(c1s[st - 1 - base1s]),
                                "k_avg60": float(np.mean(c1s[st - 60 - base1s:st - base1s])), "k_tw": k_tw,
                                "s_end_b": float(c1s[st + W - 1 - base1s]), "s_end_tw": tw(st + W)})
                tok = up_token(e)
                hist = prices.get(st // BLOCK * BLOCK, {}).get(tok) or []
                seen = {}
                for h in hist:
                    t = int(h["t"]) + t_shift
                    tau = st + W - t
                    if 60 < tau <= W - 60:
                        seen[(t - st) // 60] = (t, float(h["p"]))  # one sample per minute (last)
                for t, p in seen.values():
                    rows.append((slug, asset, win, st, t, st + W - t, p, k_b, k_tw, fee, y))
        o = pd.DataFrame(rows, columns=["slug", "asset", "window", "start", "t", "tau", "mid", "K", "K_tw",
                                        "fee", "y"])
        t = o["t"].values
        o["S"] = c1s[t - 1 - base1s]
        o["S_lag"] = c1s[t - 1 - S_LAG - base1s]
        for off in offsets:
            o[f"S{off:+d}"] = c1s[np.clip(t - 1 + off - base1s, 0, len(c1s) - 1)]
        idx = ((t // 60) * 60 - 60 - base1m) // 60  # last completed 1m bar at time t (as paper._features)
        X = model.har.features_at(m, df.index, idx)
        tau = o["tau"].values.astype(float)
        v = model.var_eff(X, tau)
        nu, c = model.tcal.at(np.maximum(tau / 60.0, 1.0))
        s = c * np.sqrt(v * (nu - 2.0) / nu)
        o["nu"] = nu
        lnS = np.log(o["S"].values)
        o["z"] = (np.log(o["K"].values) - lnS) / s
        o["z_tw"] = (np.log(o["K_tw"].values) - lnS) / s
        o["p_model"] = stats.t.sf(o["z"].values, nu)
        o["p_model_tw"] = stats.t.sf(o["z_tw"].values, nu)
        o["s"] = s
        o["z_twl"] = (np.log(o["K_tw"].values) - np.log(o["S_lag"].values)) / s
        o["z_l"] = (np.log(o["K"].values) - np.log(o["S_lag"].values)) / s
        o["p_model_l"] = stats.t.sf(o["z_l"].values, nu)
        o["p_model_twl"] = stats.t.sf(o["z_twl"].values, nu)
        chk = model.prob_up(o["S"].values[:500], o["K"].values[:500], X[:500], tau[:500])
        assert np.allclose(chk, o["p_model"].values[:500]), "model reimplementation mismatch"
        for off in offsets:
            o[f"p_model{off:+d}"] = model.prob_up(o[f"S{off:+d}"].values, o["K"].values, X, tau)
        o["sd_pct"] = s * np.sqrt(nu / (nu - 2.0)) * 100  # model sd of ln(settle/S), %
        frames.append(o)
        print(f"[ds] {asset}: {len(o)} obs", flush=True)
    obs = pd.concat(frames, ignore_index=True)
    obs = obs[np.isfinite(obs["y"])].reset_index(drop=True)
    return obs, pd.DataFrame(markets)


# --------------------------------------------------------------------------- metrics
EPS = 1e-3
TAU_BINS, TAU_LAB = [60, 180, 360, 600, 840], ["1-3", "3-6", "6-10", "10-14"]
PX_BINS, PX_LAB = [0, .15, .3, .7, .85, 1.0001], ["0-0.15", "0.15-0.3", "0.3-0.7", "0.7-0.85", "0.85-1"]
W_GRID = np.round(np.arange(0.0, 1.0001, 0.02), 2)
L_GRID = np.round(np.arange(0.5, 2.0001, 0.01), 2)
GROUPS = [f"{a} {w}" for w in ("15m", "5m") for a in ASSETS]
NAMES = {"mid": "mercado", "p_model": "modelo", "p_blend": "blend", "p_resc": "reesc.",
         "p_model_l": "modelo S−10s", "p_blend_l": "blend (modelo S−10s)", "p_resc_l": "reesc. (modelo S−10s)",
         "p_model_tw": "modelo K-TWAP", "p_blend_tw": "blend K-TWAP", "p_resc_tw": "reesc. K-TWAP",
         "p_model_twl": "modelo K-TWAP S−10s", "p_blend_twl": "blend S−10s", "p_resc_twl": "reesc. S−10s"}
RANGES = {"todo": (0.03, 0.97), "0.25-0.75": (0.25, 0.75), "0.5-0.95": (0.5, 0.95)}
HS, MES = (0.005, 0.01), (0.02, 0.03, 0.05, 0.08)
MATRICES = [("p_model", "full"), ("p_model_l", "full"), ("p_blend_l", "cf"), ("p_model_twl", "full"),
            ("p_resc_twl", "cf"), ("p_blend_twl", "cf")]
SAMPLE_LAB = {"full": "muestra completa", "h2": "2ª mitad", "cf": "muestra completa, cross-fit"}


def logit(p):
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p))


def sigm(x):
    return 1.0 / (1.0 + np.exp(-x))


def logloss(p, y) -> float:
    p = np.clip(np.asarray(p, float), EPS, 1 - EPS)
    y = np.asarray(y, float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))) if len(y) else np.nan


def brier(p, y) -> float:
    return float(np.mean((np.asarray(p) - np.asarray(y)) ** 2)) if len(y) else np.nan


def fit_w(pm, pk, y) -> float:
    lm, lk = logit(pm), logit(pk)
    return float(W_GRID[int(np.argmin([logloss(sigm(w * lm + (1 - w) * lk), y) for w in W_GRID]))])


def fit_lambda(z, nu, y) -> float:
    from scipy import stats
    return float(L_GRID[int(np.argmin([logloss(stats.t.sf(z / lam, nu), y) for lam in L_GRID]))])


def add_blends(obs: pd.DataFrame, t_mid: int) -> dict:
    """Per asset x window: w and lambda fitted on one half and applied to the other (2-fold
    cross-fitting), so every row has an out-of-sample blend / rescaled model. The 'h1' fit is
    the one applied to the second half (the headline: fit on 1st half, evaluate on 2nd)."""
    from scipy import stats

    obs["half"] = np.where(obs["start"] < t_mid, 1, 2)
    fits = {}
    for sfx in ("", "_l", "_tw", "_twl"):
        pm, z = f"p_model{sfx}", f"z{sfx}"
        obs[f"p_blend{sfx}"], obs[f"p_resc{sfx}"] = np.nan, np.nan
        for g, d in obs.groupby("group"):
            f = fits.setdefault(g, {})
            for fit_h, app_h in ((1, 2), (2, 1)):
                tr, ap = d[d.half == fit_h], d[d.half == app_h]
                w = fit_w(tr[pm], tr.mid, tr.y)
                lam = fit_lambda(tr[z].values, tr.nu.values, tr.y.values)
                obs.loc[ap.index, f"p_blend{sfx}"] = sigm(w * logit(ap[pm]) + (1 - w) * logit(ap.mid))
                obs.loc[ap.index, f"p_resc{sfx}"] = stats.t.sf(ap[z].values / lam, ap.nu.values)
                f[f"w{sfx}_h{fit_h}"], f[f"lam{sfx}_h{fit_h}"] = w, lam
        tr = obs[obs.half == 1]
        fits.setdefault("TODOS", {}).update({f"w{sfx}_h1": fit_w(tr[pm], tr.mid, tr.y),
                                             f"lam{sfx}_h1": fit_lambda(tr[z].values, tr.nu.values, tr.y.values)})
    return fits


def score_table(d: pd.DataFrame, by, ll_cols, br_cols) -> pd.DataFrame:
    out = []
    for k, g in d.groupby(by, observed=True):
        r = {"grupo": k if not isinstance(k, tuple) else " ".join(map(str, k)), "n": len(g),
             "mercados": g.slug.nunique()}
        for c in ll_cols:
            r[f"LL {NAMES[c]}"] = logloss(g[c], g.y)
        for c in br_cols:
            r[f"Brier {NAMES[c]}"] = brier(g[c], g.y)
        out.append(r)
    return pd.DataFrame(out)


# --------------------------------------------------------------------------- P&L
def simulate(d: pd.DataFrame, prob: str, hs: float, me: float, lo: float, hi: float, stake=100.0):
    """Value rule on every (market, minute): buy side X if P(X) - (ask + fee(ask)) >= me,
    ask = mid + hs, $stake all-in per signal, held to resolution."""
    p, mid, rate, y = d[prob].values, d["mid"].values, d["fee"].values, d["y"].values
    out = []
    for side, q, ask, win in (("UP", p, mid + hs, y), ("DOWN", 1 - p, 1 - mid + hs, 1 - y)):
        cost = ask + rate * ask * (1 - ask)
        edge = q - cost
        ok = (edge >= me) & (ask >= lo) & (ask <= hi)
        t = d.loc[ok, ["slug", "group", "window", "tau", "half"]].copy()
        t["side"], t["ask"], t["cost"], t["edge"], t["q"] = side, ask[ok], cost[ok], edge[ok], q[ok]
        t["win"] = win[ok]
        t["pnl"] = stake / cost[ok] * win[ok] - stake
        out.append(t)
    t = pd.concat(out)
    t["stake"] = stake
    return t


def boot_roi(t: pd.DataFrame, B: int = 1000, seed: int = 0) -> tuple[float, float]:
    """90% interval of P&L per $ staked, resampling whole markets."""
    if t.empty:
        return np.nan, np.nan
    g = t.groupby("slug")[["pnl", "stake"]].sum().values
    rng = np.random.default_rng(seed)
    roi = []
    for _ in range(B // 100):
        i = rng.integers(0, len(g), size=(100, len(g)), dtype=np.int32)
        roi.append(g[i, 0].sum(1) / g[i, 1].sum(1))
    roi = np.concatenate(roi)
    return float(np.quantile(roi, 0.05)), float(np.quantile(roi, 0.95))


def summarize(t: pd.DataFrame, boot=True) -> dict:
    if t.empty:
        return {"n": 0, "mercados": 0, "pnl": 0.0, "roi": np.nan, "hit": np.nan, "roi_esp": np.nan,
                "ci_lo": np.nan, "ci_hi": np.nan, "ask_med": np.nan}
    lo, hi = boot_roi(t) if boot else (np.nan, np.nan)
    return {"n": len(t), "mercados": t.slug.nunique(), "pnl": float(t.pnl.sum()),
            "roi": float(t.pnl.sum() / t.stake.sum()), "hit": float(t.win.mean()),
            "roi_esp": float((t.edge / t.cost).mean()), "ci_lo": lo, "ci_hi": hi,
            "ask_med": float(t.ask.median())}


# --------------------------------------------------------------------------- report helpers
def md_table(df: pd.DataFrame, fmt: dict | None = None) -> str:
    fmt = fmt or {}
    cols = list(df.columns)

    def f(c, v):
        if isinstance(v, str):
            return v
        if v is None or (isinstance(v, float) and not np.isfinite(v)):
            return "–"
        if c in fmt:
            return fmt[c](v)
        if isinstance(v, (int, np.integer)):
            return f"{v:,}"
        return f"{v:.4f}"

    lines = ["| " + " | ".join(map(str, cols)) + " |",
             "|" + "|".join("---" if i == 0 else "---:" for i in range(len(cols))) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(f(c, r[c]) for c in cols) + " |")
    return "\n".join(lines)


def pct(v):
    return f"{100 * v:+.1f}%"


def usd(v):
    return f"{v:+,.0f}"


def ci_str(lo, hi):
    return f"[{100 * lo:+.0f}, {100 * hi:+.0f}]" if np.isfinite(lo) else "–"


# --------------------------------------------------------------------------- live check
def live_lag_check() -> pd.DataFrame | None:
    """Compare the price-history mid with the live book recorded by the paper trader
    (runs/paper_*/ticks.csv: ask_up / ask_dn every 5 s): at which shift d does
    price-history(t) best match the live mid(t + d)?"""
    files = sorted(ROOT.glob("runs/paper_*/ticks.csv"))
    if not files:
        return None
    tk = pd.concat([pd.read_csv(f) for f in files]).dropna(subset=["ask_up", "ask_dn"])
    tk["mid"] = (tk.ask_up + 1 - tk.ask_dn) / 2
    cache = CACHE / "live_check"
    cache.mkdir(parents=True, exist_ok=True)
    out = []
    for slug, g in tk.groupby("slug"):
        st, W = int(slug.rsplit("-", 1)[1]), WINDOWS[slug.split("-")[2]]
        if time.time() < st + W + 120:
            continue
        f = cache / f"{slug}.json"
        if f.exists():
            h = json.loads(f.read_text())
        else:
            ev = http("GET", f"{GAMMA}/events", params={"slug": slug})
            if not ev:
                continue
            tok = up_token(_trim_event(ev[0]))
            h = http("POST", f"{CLOB}/batch-prices-history",
                     body={"markets": [tok], "start_ts": st, "end_ts": st + W, "fidelity": 1})["history"].get(tok, [])
            f.write_text(json.dumps(h))
        ts_, mid = g.sort_values("ts").ts.values, g.sort_values("ts").mid.values
        for x in h:
            t = x["t"]
            if not (st + 30 < t < st + W - 30):
                continue
            for d in range(-30, 11, 2):
                k = np.argmin(np.abs(ts_ - (t + d)))
                if abs(ts_[k] - (t + d)) <= 3:
                    out.append((slug, t, d, abs(x["p"] - mid[k])))
    if not out:
        return None
    o = pd.DataFrame(out, columns=["slug", "t", "d", "err"])
    r = o.groupby("d").err.agg(["mean", "median", "count"]).reset_index()
    r.columns = ["d (s)", "|ph(t) − mid_vivo(t+d)| medio", "mediana", "n"]
    r.attrs["markets"], r.attrs["points"] = o.slug.nunique(), o.t.nunique()
    return r


# --------------------------------------------------------------------------- analysis
def analyze(t_start: int, t_end: int):
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    pkl = CACHE / f"obs_{t_start}_{t_end}.pkl"
    if pkl.exists():
        obs, mk = pd.read_pickle(pkl)
    else:
        obs, mk = build_dataset(t_start, t_end)
        pd.to_pickle((obs, mk), pkl)
    obs["group"] = obs.asset + " " + obs.window
    mk["group"] = mk.asset + " " + mk.window
    t_mid = t_start + (t_end - t_start) // 2
    fits = add_blends(obs, t_mid)
    obs["tau_b"] = pd.cut(obs.tau, TAU_BINS, labels=TAU_LAB)
    obs["px_b"] = pd.cut(obs.mid, PX_BINS, labels=PX_LAB, right=False)
    obs["group"] = pd.Categorical(obs.group, GROUPS, ordered=True)
    mk["group"] = pd.Categorical(mk.group, GROUPS, ordered=True)
    obs["window"] = pd.Categorical(obs.window, ["15m", "5m"], ordered=True)
    c = {"t_start": t_start, "t_end": t_end, "t_mid": t_mid, "fits": fits}

    # ---------------- 0. data, fees, basis / settlement rule
    cov = []
    for g in GROUPS:
        a, b = mk[mk.group == g], obs[obs.group == g]
        cov.append({"grupo": g, "mercados": len(a), "resueltos": int(np.isfinite(a.up_won).sum()),
                    "con precio": b.slug.nunique(), "obs": len(b), "obs/mercado": len(b) / max(b.slug.nunique(), 1),
                    "% Up": a.up_won.mean()})
    c["cov"] = pd.DataFrame(cov)
    fee_t = []
    for g in GROUPS:
        a = mk[mk.group == g]
        for rate, b in a.groupby("fee"):
            fee_t.append({"grupo": g, "fee rate": f"{rate:.3f}", "mercados": len(b),
                          "desde": pd.Timestamp(b.start.min(), unit="s").strftime("%m-%d %H:%M"),
                          "hasta": pd.Timestamp(b.start.max(), unit="s").strftime("%m-%d %H:%M")})
    c["fee_t"] = pd.DataFrame(fee_t)
    mk_ok = mk[np.isfinite(mk.up_won) & mk.ptb.notna()].copy()
    mk_ok["ptb"] = mk_ok.ptb.astype(float)
    bas = []
    for a in ASSETS:
        d = mk_ok[mk_ok.asset == a]
        d5 = d[d.window == "5m"].sort_values("start")  # consecutive 5-min strikes
        r = {"activo": a, "n": len(d)}
        for col, lab in (("k_spot", "spot"), ("k_b", "open 1m"), ("k_avg60", "media [-60,0)"), ("k_tw", "media [-64,-4)")):
            bp = (d5[col] - d5.ptb) / d5.ptb * 1e4
            r[f"σ Δbase {lab} (bp)"] = float(np.std(np.diff(bp.values)))
        diff = d.k_b - d.ptb
        r["base open−ptb mediana $"] = diff.median()
        r["p5 $"], r["p95 $"] = diff.quantile(.05), diff.quantile(.95)
        r["base mediana bp"] = float(((d.k_b - d.ptb) / d.ptb * 1e4).median())
        r["proxy=oficial (spot/open)"] = float(((d.s_end_b >= d.k_b).astype(float) == d.up_won).mean())
        r["proxy=oficial (TWAP)"] = float(((d.s_end_tw >= d.k_tw).astype(float) == d.up_won).mean())
        fin = d[d.final.notna()]
        r["final≥ptb = oficial"] = float(((fin.final.astype(float) >= fin.ptb) == fin.up_won).mean())
        bas.append(r)
    c["bas"] = pd.DataFrame(bas)

    # ---------------- 1. scores
    h2 = obs[obs.half == 2]
    full, oos, oos2 = [], [], []
    for g in GROUPS + ["TODOS"]:
        d = obs if g == "TODOS" else obs[obs.group == g]
        d2 = h2 if g == "TODOS" else h2[h2.group == g]
        f = fits[g]
        full.append({"grupo": g, "n": len(d), "mercados": d.slug.nunique(),
                     "LL mercado": logloss(d.mid, d.y), "LL modelo": logloss(d.p_model, d.y),
                     "LL modelo S−10s": logloss(d.p_model_l, d.y),
                     "LL modelo K-TWAP": logloss(d.p_model_tw, d.y), "LL K-TWAP S−10s": logloss(d.p_model_twl, d.y),
                     "Brier mercado": brier(d.mid, d.y), "Brier modelo": brier(d.p_model, d.y),
                     "Brier modelo K-TWAP": brier(d.p_model_tw, d.y), "Brier K-TWAP S−10s": brier(d.p_model_twl, d.y)})
        oos2.append({"grupo": g, "n": len(d2), "LL mercado": logloss(d2.mid, d2.y),
                     "LL modelo S−10s (K open)": logloss(d2.p_model_l, d2.y),
                     "LL blend (K open S−10s)": logloss(d2.p_blend_l, d2.y), "w (K open S−10s)": f["w_l_h1"],
                     "LL modelo S−10s": logloss(d2.p_model_twl, d2.y), "LL blend S−10s": logloss(d2.p_blend_twl, d2.y),
                     "w S−10s": f["w_twl_h1"], "LL reesc. S−10s": logloss(d2.p_resc_twl, d2.y),
                     "λ S−10s": f["lam_twl_h1"], "Brier mercado": brier(d2.mid, d2.y),
                     "Brier blend S−10s": brier(d2.p_blend_twl, d2.y), "Brier reesc. S−10s": brier(d2.p_resc_twl, d2.y)})
        oos.append({"grupo": g, "n": len(d2), "LL mercado": logloss(d2.mid, d2.y),
                    "LL modelo": logloss(d2.p_model, d2.y), "LL blend": logloss(d2.p_blend, d2.y), "w": f["w_h1"],
                    "LL modelo K-TWAP": logloss(d2.p_model_tw, d2.y), "LL blend K-TWAP": logloss(d2.p_blend_tw, d2.y),
                    "w K-TWAP": f["w_tw_h1"], "LL reesc. K-TWAP": logloss(d2.p_resc_tw, d2.y), "λ K-TWAP": f["lam_tw_h1"],
                    "Brier mercado": brier(d2.mid, d2.y), "Brier blend": brier(d2.p_blend, d2.y),
                    "Brier blend K-TWAP": brier(d2.p_blend_tw, d2.y)})
    c["full"], c["oos"], c["oos2"] = pd.DataFrame(full), pd.DataFrame(oos), pd.DataFrame(oos2)
    ll = ("mid", "p_model", "p_model_l", "p_blend_l", "p_model_twl", "p_resc_twl", "p_blend_twl")
    br = ("mid", "p_model", "p_blend_twl")
    c["by_tau"] = score_table(obs, ["window", "tau_b"], ll, br)
    c["by_tau_btc"] = score_table(obs[obs.asset == "btc"], ["window", "tau_b"], ll, br)
    c["by_px"] = score_table(obs, ["window", "px_b"], ll, br)

    fav_up = obs.mid >= 0.5
    fav = pd.DataFrame({"window": obs.window, "q_mkt": np.where(fav_up, obs.mid, 1 - obs.mid),
                        "won": np.where(fav_up, obs.y, 1 - obs.y), "slug": obs.slug})
    for col in ("p_model", "p_model_l", "p_model_twl", "p_resc_twl", "p_blend_twl"):
        fav[col] = np.where(fav_up, obs[col], 1 - obs[col])
    fav["b"] = pd.cut(fav.q_mkt, [0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0001], right=False,
                      labels=["0.5-0.6", "0.6-0.7", "0.7-0.8", "0.8-0.9", "0.9-0.95", "0.95-1"])
    fav_t = []
    for (w, b), g in fav.groupby(["window", "b"], observed=True):
        se = np.sqrt(g.won.mean() * (1 - g.won.mean()) / max(g.slug.nunique(), 1))
        fav_t.append({"ventana": w, "precio favorito": b, "n": len(g), "mercado": g.q_mkt.mean(),
                      "modelo": g.p_model.mean(), "modelo S−10s": g.p_model_l.mean(),
                      "K-TWAP S−10s": g.p_model_twl.mean(), "reesc. S−10s": g.p_resc_twl.mean(),
                      "blend S−10s": g.p_blend_twl.mean(), "realizado": g.won.mean(), "±1 SE": se})
    c["fav_t"] = pd.DataFrame(fav_t)

    # ---------------- 2. disagreement
    dis_edges = [-1, -0.15, -0.08, -0.04, -0.02, 0.02, 0.04, 0.08, 0.15, 1]
    dis_lab = ["<-0.15", "-0.15..-0.08", "-0.08..-0.04", "-0.04..-0.02", "-0.02..0.02", "0.02..0.04",
               "0.04..0.08", "0.08..0.15", ">0.15"]
    for key, col in (("dis_t", "p_model"), ("dis_l", "p_model_l"), ("dis_twl", "p_model_twl")):
        b = pd.cut(obs[col] - obs.mid, dis_edges, labels=dis_lab)
        rows = []
        for (w, bb), g in obs.groupby([obs.window, b], observed=True):
            rows.append({"ventana": w, "modelo − mercado": bb, "n": len(g), "mercado": g.mid.mean(),
                         "modelo": g[col].mean(), "realizado": g.y.mean(),
                         "LL mercado": logloss(g.mid, g.y), "LL modelo": logloss(g[col], g.y)})
        c[key] = pd.DataFrame(rows)
    itm = obs.K_tw < obs.S
    conf = []
    for (w, b), g in obs.groupby(["window", "tau_b"], observed=True):
        i = itm[g.index]
        gap = np.where(i, g.p_model - g.mid, g.mid - g.p_model)
        gap_tw = np.where(i, g.p_model_tw - g.mid, g.mid - g.p_model_tw)
        conf.append({"ventana": w, "tau (min)": b, "n": len(g), "modelo−mercado lado ITM (mediana)": np.median(gap),
                     "% modelo menos seguro": float((gap < 0).mean()),
                     "K-TWAP: mediana": np.median(gap_tw), "K-TWAP: % menos seguro": float((gap_tw < 0).mean()),
                     "sd modelo % (mediana)": g.sd_pct.median()})
    c["conf_t"] = pd.DataFrame(conf)
    off = []
    for o in (-10, -5, 0, 5):
        col = "p_model" if o == 0 else f"p_model{o:+d}"
        off.append({"S en t_muestra + (s)": f"{o:+d}", "LL modelo": logloss(obs[col], obs.y),
                    "corr(logit modelo, logit mercado)": float(np.corrcoef(logit(obs[col]), logit(obs.mid))[0, 1]),
                    "|modelo − mercado| medio": float(np.mean(np.abs(obs[col] - obs.mid)))})
    c["off_t"] = pd.DataFrame(off)

    # ---------------- 3. P&L
    sets = [("p_model", "full"), ("p_model_l", "full"), ("p_model_tw", "full"), ("p_model_twl", "full"),
            ("p_model_l", "h2"), ("p_blend_l", "h2"), ("p_blend_l", "cf"),
            ("p_model", "h2"), ("p_blend", "h2"), ("p_model_tw", "h2"), ("p_blend_tw", "h2"), ("p_resc_tw", "h2"),
            ("p_model_twl", "h2"), ("p_blend_twl", "h2"), ("p_resc_twl", "h2"),
            ("p_blend_twl", "cf"), ("p_resc_twl", "cf")]
    grid, keep = [], {}
    for prob, sample in sets:
        d = h2 if sample == "h2" else obs  # "cf" = full sample, cross-fitted w / lambda
        for hs in HS:
            for me in MES:
                for rname, (lo, hi) in RANGES.items():
                    t = simulate(d, prob, hs, me, lo, hi)
                    keep[(prob, sample, hs, me, rname)] = t
                    for g in GROUPS + ["TODOS"]:
                        tg = t if g == "TODOS" else t[t.group == g]
                        grid.append({"prob": prob, "muestra": sample, "half_spread": hs, "min_edge": me,
                                     "rango": rname, "grupo": g, **summarize(tg)})
        print(f"[pnl] {prob} {sample} done", flush=True)
    grid = pd.DataFrame(grid)
    grid.to_csv(CSV_DIR / "pnl_grid.csv", index=False)
    c["grid"] = grid

    def sel(prob, sample, hs, me, rname, g):
        return grid[(grid.prob == prob) & (grid.muestra == sample) & (grid.half_spread == hs)
                    & (grid.min_edge == me) & (grid.rango == rname) & (grid.grupo == g)].iloc[0]

    def roi_matrix(prob, sample, rname):
        rows = []
        for g in GROUPS + ["TODOS"]:
            r = {"grupo": g}
            for hs in HS:
                for me in MES:
                    x = sel(prob, sample, hs, me, rname, g)
                    r[f"hs{hs} e{me}"] = f"{100 * x.roi:+.1f}% ({x.n})" if x.n else "– (0)"
            rows.append(r)
        return pd.DataFrame(rows)

    def detail(prob, sample, hs, me, rname):
        rows = []
        for g in GROUPS + ["TODOS"]:
            x = sel(prob, sample, hs, me, rname, g)
            rows.append({"grupo": g, "n": int(x.n), "mercados": int(x.mercados), "P&L $": x.pnl, "P&L/$": x.roi,
                         "IC90 P&L/$ (%)": ci_str(x.ci_lo, x.ci_hi), "acierto": x.hit,
                         "P&L/$ esperado": x.roi_esp, "ask mediana": x.ask_med})
        return pd.DataFrame(rows)

    def where(prob, sample, hs=0.01, me=0.03, rname="todo"):
        t = keep[(prob, sample, hs, me, rname)].copy()
        t["ask_b"] = pd.cut(t.ask, [0.03, 0.15, 0.3, 0.5, 0.7, 0.85, 0.9701], right=False,
                            labels=["0.03-0.15", "0.15-0.3", "0.3-0.5", "0.5-0.7", "0.7-0.85", "0.85-0.97"])
        t["tau_b"] = pd.cut(t.tau, TAU_BINS, labels=TAU_LAB)
        t["cls"] = np.where(t.group.astype(str).str.startswith("btc"), "BTC", "ETH/SOL/XRP")
        out = {}
        for key, lab in (("ask_b", "ask"), ("tau_b", "tau (min)")):
            rows = []
            for (w, cl, b), g in t.groupby(["window", "cls", key], observed=True):
                s = summarize(g)
                r = {"ventana": w, "activo": cl, lab: b, "n": s["n"], "P&L $": s["pnl"], "P&L/$": s["roi"],
                     "IC90 (%)": ci_str(s["ci_lo"], s["ci_hi"]), "acierto": s["hit"], "esperado": s["roi_esp"]}
                for h in (1, 2):
                    x = g[g.half == h]
                    r[f"P&L/$ {h}ª mitad"] = float(x.pnl.sum() / x.stake.sum()) if len(x) else np.nan
                rows.append(r)
            out[key] = pd.DataFrame(rows)
        return out["ask_b"], out["tau_b"]

    c["mat"] = {(pr, sm, r): roi_matrix(pr, sm, r) for pr, sm in MATRICES for r in RANGES}
    c["det"] = {(pr, sm, r): detail(pr, sm, 0.01, 0.03, r) for pr, sm in MATRICES for r in RANGES}
    c["where"] = {(pr, sm): where(pr, sm) for pr, sm in MATRICES}
    for (pr, sm), (a, b) in c["where"].items():
        a.to_csv(CSV_DIR / f"pnl_{pr}_{sm}_by_ask.csv", index=False)
        b.to_csv(CSV_DIR / f"pnl_{pr}_{sm}_by_tau.csv", index=False)

    h2probs = ("p_model", "p_model_l", "p_blend_l", "p_model_twl", "p_blend_twl", "p_resc_twl")
    cmp = {}
    for rname in RANGES:
        rows = []
        for g in GROUPS + ["TODOS"]:
            r = {"grupo": g}
            for prob in h2probs:
                x = sel(prob, "h2", 0.01, 0.03, rname, g)
                r[NAMES[prob]] = f"{100 * x.roi:+.1f}% ({x.n}) {ci_str(x.ci_lo, x.ci_hi)}" if x.n else "– (0)"
            rows.append(r)
        cmp[rname] = pd.DataFrame(rows)
    c["cmp"] = cmp
    pooled = []
    for prob in h2probs:
        for rname in RANGES:
            r = {"prob": NAMES[prob], "rango ask": rname}
            for hs in HS:
                for me in MES:
                    x = sel(prob, "h2", hs, me, rname, "TODOS")
                    r[f"hs{hs} e{me}"] = f"{100 * x.roi:+.1f}% ({x.n})" if x.n else "– (0)"
            pooled.append(r)
    c["pooled_h2"] = pd.DataFrame(pooled)

    # candidate rules (hs 0.01): baseline vs fixed K / rescaled scale / price range / tau filter
    cands = [("A  modelo actual S−10s, ask todo, edge≥0.03", "p_model_l", (0.03, 0.97), 0.03, 840),
             ("B  modelo actual S−10s, ask 0.30–0.85, edge≥0.05", "p_model_l", (0.30, 0.85), 0.05, 840),
             ("C  reesc. K-TWAP S−10s, ask 0.30–0.85, edge≥0.05", "p_resc_twl", (0.30, 0.85), 0.05, 840),
             ("D  reesc. K-TWAP S−10s, ask 0.30–0.85, edge≥0.08", "p_resc_twl", (0.30, 0.85), 0.08, 840),
             ("E  = C con τ ≤ 6 min", "p_resc_twl", (0.30, 0.85), 0.05, 360),
             ("F  blend S−10s (w≈0.3), ask 0.30–0.85, edge≥0.03", "p_blend_twl", (0.30, 0.85), 0.03, 840)]
    rows = []
    for lab, prob, (lo, hi), me, tmax in cands:
        for sample, d in (("2ª mitad", h2), ("completa/cross-fit", obs)):
            t = simulate(d[d.tau <= tmax], prob, 0.01, me, lo, hi)
            r = {"regla": lab, "muestra": sample}
            for name, sub in (("5m", t[t.window == "5m"]), ("15m", t[t.window == "15m"]),
                              ("BTC 5m", t[t.group == "btc 5m"]), ("todos", t)):
                s = summarize(sub)
                r[name] = (f"{100 * s['roi']:+.1f}% (n {s['n']}) {ci_str(s['ci_lo'], s['ci_hi'])} esp {100 * s['roi_esp']:+.0f}%"
                           if s["n"] else "– (0)")
            rows.append(r)
    c["cand"] = pd.DataFrame(rows)
    c["cand"].to_csv(CSV_DIR / "candidates.csv", index=False)

    try:
        c["live"] = live_lag_check()
    except Exception as e:  # noqa: BLE001
        print(f"[live] skipped: {e}", flush=True)
        c["live"] = None

    # ---------------- 4. liquidity
    liq = []
    for g in GROUPS:
        a = mk[mk.group == g]
        liq.append({"grupo": g, "mercados": len(a), "volumen mediano $": a.volume.median(),
                    "p25 $": a.volume.quantile(.25), "p75 $": a.volume.quantile(.75), "media $": a.volume.mean()})
    c["liq"] = pd.DataFrame(liq)

    for k in ("cov", "fee_t", "bas", "full", "oos", "oos2", "by_tau", "by_tau_btc", "by_px", "fav_t", "dis_t", "dis_l", "dis_twl",
              "conf_t", "off_t", "liq", "pooled_h2"):
        c[k].to_csv(CSV_DIR / f"{k}.csv", index=False)
    pd.to_pickle({k: v for k, v in c.items()}, CACHE / "analysis_ctx.pkl")
    write_report(c)
    print(f"report -> {REPORT}", flush=True)
    return c, obs, mk


def live_md(r) -> str:
    if r is None or r.empty:
        return ""
    best = int(r.loc[r.iloc[:, 1].idxmin(), "d (s)"])
    return ("\n**Comprobación con el libro en vivo** (ticks del simulador, `runs/paper_*/ticks.csv`, mid = (ask_up + 1 − "
            f"ask_dn)/2 cada 5 s; {r.attrs['markets']} mercados BTC 15m, {r.attrs['points']} muestras de price-history). "
            f"El valor que `prices-history` sella en t coincide con el libro real de t{best:+d} s: **la marca de tiempo "
            "llega ~10 s tarde**. Comparar el mid de t con Binance de t da al modelo ~10 s de ventaja ficticia; por eso "
            "las variantes *S−10s* son la comparación honesta.\n\n"
            + md_table(r.iloc[::2].reset_index(drop=True), {"|ph(t) − mid_vivo(t+d)| medio": lambda v: f"{v:.4f}",
                                                           "mediana": lambda v: f"{v:.4f}", "d (s)": lambda v: f"{v:+.0f}",
                                                           "n": lambda v: f"{v:.0f}"}))


def write_report(c: dict):
    f2 = lambda v: f"{v:.2f}"  # noqa: E731
    f3 = lambda v: f"{v:.3f}"  # noqa: E731
    p1 = lambda v: f"{100 * v:.1f}%"  # noqa: E731
    ts = lambda t: pd.Timestamp(t, unit="s").strftime("%Y-%m-%d %H:%M")  # noqa: E731
    sc = lambda df: {k: (lambda v: f"{v:.4f}") for k in df.columns if k.startswith(("LL", "Brier"))}  # noqa: E731
    dfmt = {"P&L $": usd, "P&L/$": pct, "acierto": p1, "P&L/$ esperado": pct, "ask mediana": f3, "esperado": pct,
            "P&L/$ 1ª mitad": pct, "P&L/$ 2ª mitad": pct}
    L = ["# Estudio de edge: modelo HAR+t vs precio de Polymarket (Crypto Up or Down)\n",
         f"Generado por `scripts/edge_study.py`. Mercados que empiezan entre **{ts(c['t_start'])}** y "
         f"**{ts(c['t_end'])} UTC** (14 días). 1ª mitad = empiezan antes de {ts(c['t_mid'])} UTC.\n",
         "<!--CONCLUSIONES-->\n",
         "## 0. Datos y método\n",
         "- **Mercados**: Gamma `GET /events?slug=…&slug=…` (80 slugs por llamada): `outcomePrices`, `clobTokenIds`, "
         "`feeSchedule.rate`, `volumeNum`, `eventMetadata.priceToBeat/finalPrice`. 21 504 mercados, todos resueltos.\n"
         "- **Precio de mercado**: CLOB `POST /batch-prices-history` (máx. 20 tokens/llamada, `fidelity=1`) del token "
         "Up. Para mercados cerrados **sí devuelve historia** (también `GET /prices-history?market=…&startTs&endTs"
         "&fidelity=1`): ~1 muestra/min del *midpoint* (medios ticks: 0.515, 0.9995…), con marca de tiempo irregular "
         "(10–40 s pasado el minuto). No hay bid/ask histórico: el ask se aproxima como mid + half_spread.\n"
         "- **Spot**: Binance REST klines. 1m (desde 2 días antes, por los lags HAR de hasta 1440 min) → features "
         "como `paper._features()` (última vela de 1m **completada** en el instante de la muestra). 1s → S en el "
         "segundo exacto de cada muestra de Polymarket.\n"
         "- **Variantes del modelo** (mismo HAR + t de `models/model.json`):\n"
         "  - *modelo* = K = open de la vela 1m de Binance al inicio y S = Binance en la marca t del mid (lo pedido).\n"
         "  - *modelo S−10s* = igual pero S = Binance en t−10 s. **La marca de `prices-history` llega ~10 s tarde** "
         "(sección 2), así que esta es la comparación con la misma información que el mid; *modelo* va con ventaja "
         "ficticia.\n"
         "  - *K-TWAP* = K = media de Binance 1 s en [inicio−64 s, inicio−4 s), que es como se forma `priceToBeat` "
         "(tabla de base). *K-TWAP S−10s* = K-TWAP + S de t−10 s.\n"
         "  - *reesc. S−10s* = K-TWAP S−10s con la escala de la t × λ (λ≈0.75). *blend S−10s* = blend de K-TWAP "
         "S−10s con el mercado. *blend (modelo S−10s)* = blend del modelo tal cual (K open) con el mercado.\n"
         "  - Muestras de P&L: *muestra completa*; *2ª mitad* (w/λ de la 1ª); *cross-fit* (cada mitad con w/λ de la "
         "otra: todo fuera de muestra).\n"
         "- **Observación** = (mercado, minuto) con 60 s < τ ≤ ventana − 60 s (15m: τ≈1–14 min; 5m: τ≈1–4 min). "
         "Sin TWAP de liquidación en el último minuto (excluido). `models/model.json` (ajustado en BTC/Bitstamp) "
         "se aplica tal cual a ETH/SOL/XRP.\n"
         "- **Blend**: logit(p) = w·logit(modelo) + (1−w)·logit(mercado), w∈[0,1] por grupo, ajustado (log loss) en "
         "la 1ª mitad y evaluado en la 2ª. En tablas por τ/precio se usa *cross-fitting* (w de la mitad contraria) "
         "para que todas las filas sean fuera de muestra. **Reesc.** = modelo con la escala de la t × λ (λ<1 = menos "
         "volatilidad), ajustado igual.\n"
         "- Log loss con p recortada a [0.001, 0.999]. IC90 = bootstrap por mercado (1000 remuestreos).\n",
         "**Cobertura**\n", md_table(c["cov"], {"obs/mercado": lambda v: f"{v:.1f}", "% Up": p1}),
         "\n**Fee rate (`feeSchedule.rate`) por periodo** — BTC pasó de 0.01 a 0.05 durante la muestra\n",
         md_table(c["fee_t"]),
         "\n**Base Binance − Chainlink y regla de liquidación**. *σ Δbase*: desviación del cambio de (K_x − "
         "priceToBeat) entre strikes consecutivos de 5 min, en bp (menor = K_x replica mejor el priceToBeat). "
         "*proxy=oficial*: % de mercados en que el signo de Binance (final vs inicio) coincide con el resultado oficial.\n",
         md_table(c["bas"], {k: (lambda v: f"{v:.2f}") for k in c["bas"].columns if "σ" in k or "bp" in k}
                  | {"base open−ptb mediana $": lambda v: f"{v:+.4g}", "p5 $": lambda v: f"{v:+.4g}",
                     "p95 $": lambda v: f"{v:+.4g}", "proxy=oficial (spot/open)": p1, "proxy=oficial (TWAP)": p1,
                     "final≥ptb = oficial": p1}),
         "\n## 1. Calibración: mercado vs modelo vs blend\n",
         "**Muestra completa**\n", md_table(c["full"], sc(c["full"])),
         "\n**2ª mitad, fuera de muestra** (w, λ ajustados en la 1ª mitad)\n",
         md_table(c["oos"], sc(c["oos"]) | {"w": f2, "w K-TWAP": f2, "λ K-TWAP": f2}),
         "\n**2ª mitad, variante conservadora S−10s** (K-TWAP y S de Binance 10 s antes de la marca del mid)\n",
         md_table(c["oos2"], sc(c["oos2"]) | {"w S−10s": f2, "λ S−10s": f2, "w (K open S−10s)": f2}),
         "\n**Por τ (minutos restantes), todos los activos** (blend/reesc. con cross-fitting)\n",
         md_table(c["by_tau"], sc(c["by_tau"])),
         "\n**Por τ, solo BTC**\n", md_table(c["by_tau_btc"], sc(c["by_tau_btc"])),
         "\n**Por precio de mercado (mid del token Up), todos los activos**\n", md_table(c["by_px"], sc(c["by_px"])),
         "\n**Calibración del favorito del mercado** (lado con mid ≥ 0.5): probabilidad media asignada y frecuencia "
         "real con la que gana\n",
         md_table(c["fav_t"], {k: f3 for k in ("mercado", "modelo", "modelo S−10s", "K-TWAP S−10s", "reesc. S−10s",
                                               "blend S−10s", "realizado", "±1 SE")}),
         "\n## 2. ¿Quién acierta cuando discrepan?\n",
         "Cubetas de P_Up(modelo) − P_Up(mercado); *realizado* = frecuencia real de Up. **Modelo (K = open 1m)**:\n",
         md_table(c["dis_t"], {"mercado": f3, "modelo": f3, "realizado": f3, "LL mercado": f3, "LL modelo": f3}),
         "\n**Modelo S−10s (K open, S de 10 s antes: misma información que el mid)**:\n",
         md_table(c["dis_l"], {"mercado": f3, "modelo": f3, "realizado": f3, "LL mercado": f3, "LL modelo": f3}),
         "\n**Modelo K-TWAP S−10s** (comparación con la misma información que el mid):\n",
         md_table(c["dis_twl"], {"mercado": f3, "modelo": f3, "realizado": f3, "LL mercado": f3, "LL modelo": f3}),
         "\n**Confianza en el lado ITM** (modelo − mercado para el lado en dinero; < 0 = el modelo es menos "
         "optimista que el mercado con el lado ITM)\n",
         md_table(c["conf_t"], {"modelo−mercado lado ITM (mediana)": lambda v: f"{v:+.3f}", "% modelo menos seguro": p1,
                                "K-TWAP: mediana": lambda v: f"{v:+.3f}", "K-TWAP: % menos seguro": p1,
                                "sd modelo % (mediana)": f3}),
         "\n**Sensibilidad al instante de S** (S de Binance desplazado respecto a la marca de tiempo de Polymarket). "
         "La correlación modelo–mercado es máxima con S ~10 s *anterior*: el mid sellado en t refleja la información "
         "de ~t−10 s. Con S(t) el modelo juega con ~10 s de ventaja ficticia (por eso su LL mejora con S posterior).\n",
         md_table(c["off_t"], {"LL modelo": lambda v: f"{v:.4f}", "corr(logit modelo, logit mercado)": lambda v: f"{v:.4f}",
                               "|modelo − mercado| medio": lambda v: f"{v:.4f}"}),
         live_md(c.get("live")),
         "\n## 3. P&L simulado de la regla value\n",
         "Compra el lado X si P(X) − (ask + rate·ask·(1−ask)) ≥ min_edge, ask = mid + half_spread (mid Down = 1 − mid "
         "Up), fee rate del propio mercado, $100 por señal y minuto, a vencimiento. Rango *todo* = ask en [0.03, 0.97] "
         "(límites del bot). Celdas: P&L por $ apostado (nº operaciones). Columnas hsX eY = half_spread X, min_edge Y.\n"]
    for pr, sm in MATRICES:
        L.append(f"\n### {NAMES[pr]} ({SAMPLE_LAB[sm]})\n")
        for r in RANGES:
            L += [f"\n**P&L/$ (n) — ask {r}**\n", md_table(c["mat"][(pr, sm, r)])]
        for r in RANGES:
            L += [f"\n**Detalle hs 0.01, min_edge 0.03, ask {r}**\n", md_table(c["det"][(pr, sm, r)], dfmt)]
        a, b = c["where"][(pr, sm)]
        L += ["\n**¿Dónde gana o pierde? hs 0.01, min_edge 0.03, ask todo — por ask del lado comprado**\n",
              md_table(a, dfmt), "\n**Ídem por τ**\n", md_table(b, dfmt)]
    L += ["\n### 3a. Reglas candidatas (hs 0.01; S−10s = información igualada con el mid)\n",
          "Celdas: P&L/$ (n operaciones) [IC90 %] y P&L/$ esperado por el modelo. *2ª mitad* = fuera de muestra "
          "estricto (λ, w de la 1ª mitad); *completa/cross-fit* = 14 días, cada mitad con parámetros de la otra.\n",
          md_table(c["cand"])]
    L.append("\n### 3b. Modelo vs blend vs reescalado — solo 2ª mitad (fuera de muestra)\n")
    L.append("hs 0.01, min_edge 0.03. Celdas: P&L/$ (n) [IC90 %].\n")
    for r in RANGES:
        L += [f"\n**ask {r}**\n", md_table(c["cmp"][r])]
    L += ["\n**Rejilla completa, 2ª mitad, todos los grupos juntos**\n", md_table(c["pooled_h2"])]
    L += ["\n## 4. Liquidez (volumeNum por mercado, USDC)\n",
          md_table(c["liq"], {k: (lambda v: f"{v:,.0f}") for k in ("volumen mediano $", "p25 $", "p75 $", "media $")}),
          "\nCSV en `reports/edge_study/` (`pnl_grid.csv` = rejilla completa prob × muestra × half_spread × "
          "min_edge × rango × grupo).\n"]
    text = "\n".join(L) + "\n"
    # keep hand-written conclusions between the markers across re-runs
    a, b = "<!--CONCLUSIONES-->", "<!--/CONCLUSIONES-->"
    if REPORT.exists():
        old = REPORT.read_text(encoding="utf-8")
        if a in old and b in old:
            text = text.replace(a, old[old.index(a):old.index(b) + len(b)], 1)
    REPORT.write_text(text, encoding="utf-8")


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "analyze", "all"])
    ap.add_argument("--days", type=int, default=None)
    ap.add_argument("--only", choices=["pm", "bn"], default=None)
    args = ap.parse_args()
    t_start, t_end = get_range(args.days)
    print(f"range {pd.Timestamp(t_start, unit='s')} -> {pd.Timestamp(t_end, unit='s')} UTC", flush=True)
    if args.cmd in ("fetch", "all"):
        if args.only == "pm":
            fetch_polymarket(t_start, t_end)
        elif args.only == "bn":
            fetch_binance(t_start, t_end)
        else:
            th = threading.Thread(target=fetch_polymarket, args=(t_start, t_end))
            th.start()
            fetch_binance(t_start, t_end)
            th.join()
    if args.cmd in ("analyze", "all"):
        analyze(t_start, t_end)


if __name__ == "__main__":
    main()
