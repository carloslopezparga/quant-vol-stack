"""Walk-forward calibration backtest on real 1-minute BTC data.

What it measures: how good the probabilities are (log loss, Brier, reliability)
for every decision minute of every 5m/15m Up/Down window, out of sample, with
the model refitted monthly on data strictly before the test month.

What it cannot measure: profit against Polymarket. That needs the historical
order books (see replay.py). The "vs naive market" P&L below is a hypothetical
yardstick, not an estimate of real returns.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from .features import cumsum0, minute_variance, settlement_proxy
from .fees import taker_fee_per_share
from .har import HARSpec
from .model import TWAP_S, fit_model
from .pricing import twap_effective_variance

SPECS = {
    "tweet_HAR_t": HARSpec(lags=(1, 5, 15), calendar=False),
    "ext_HAR_t": HARSpec(lags=(1, 5, 15, 60, 240, 1440), calendar=True),
}


@dataclass
class BacktestResult:
    rows: pd.DataFrame
    fits: dict  # month -> {spec: model dict}


def _window_grid(df: pd.DataFrame, start, end, window_min: int):
    """Decision rows (i, s, tau) for windows whose start lies in [start, end)."""
    idx = df.index
    minute_of_day = (idx.hour * 60 + idx.minute).values
    pos = np.arange(len(df))
    sel = (idx >= start) & (idx < end) & (minute_of_day % window_min == 0)
    starts = pos[sel]
    starts = starts[starts + window_min - 1 < len(df)]
    e = np.arange(1, window_min)
    s_rep = np.repeat(starts, len(e))
    e_rep = np.tile(e, len(starts))
    return s_rep + e_rep - 1, s_rep, window_min - e_rep


def gaussian_p(S, K, var_eff):
    return stats.norm.sf(np.log(K / S) / np.sqrt(np.maximum(var_eff, 1e-18)))


def run(df: pd.DataFrame, first_test: str = "2025-04-01", windows=(15, 5),
        specs: dict = SPECS, ewma_halflife_min: float = 30.0, naive_days: int = 30,
        verbose: bool = True) -> BacktestResult:
    m = minute_variance(df)
    C = cumsum0(m)
    close, open_, settle = df["close"].values, df["open"].values, settlement_proxy(df)
    # EWMA per-minute variance (causal, includes minute i)
    ewma = pd.Series(m).ewm(halflife=ewma_halflife_min, adjust=False).mean().values
    naive_n = naive_days * 1440

    month_starts = pd.date_range(pd.Timestamp(first_test, tz="UTC"), df.index[-1], freq="MS")
    bounds = list(month_starts) + [df.index[-1] + pd.Timedelta(minutes=1)]
    out, fits = [], {}
    for a, b in zip(bounds[:-1], bounds[1:]):
        train_end = int(np.searchsorted(df.index.values, a.to_datetime64()))
        models = {name: fit_model(df, spec, train_end=train_end, m=m) for name, spec in specs.items()}
        fits[str(a.date())] = {k: v.to_dict() for k, v in models.items()}
        for W in windows:
            i, s, tau = _window_grid(df, a, b, W)
            if len(i) == 0:
                continue
            S, K = close[i], open_[s]
            y = (settle[s + W - 1] >= K).astype(float)
            tau_s = tau * 60.0
            rec = {"time": df.index[i], "window": W, "tau": tau, "S": S, "K": K, "y": y}
            lo = np.maximum(i + 1 - naive_n, 0)
            naive_rate = (C[i + 1] - C[lo]) / (i + 1 - lo)
            rec["naive_gauss"] = gaussian_p(S, K, twap_effective_variance(naive_rate / 60, tau_s, TWAP_S))
            rec["ewma_gauss"] = gaussian_p(S, K, twap_effective_variance(ewma[i] / 60, tau_s, TWAP_S))
            for name, mod in models.items():
                X = mod.har.features_at(m, df.index, i)
                rec[name] = mod.prob_up(S, K, X, tau_s)
                if name == "ext_HAR_t":
                    rec["ext_HAR_gauss"] = gaussian_p(S, K, mod.var_eff(X, tau_s))
            out.append(pd.DataFrame(rec))
        if verbose:
            print(f"  {a.date()} done", flush=True)
    rows = pd.concat(out, ignore_index=True)
    return BacktestResult(rows=rows, fits=fits)


# ---------------------------------------------------------------- metrics
MODEL_COLS = ["naive_gauss", "ewma_gauss", "tweet_HAR_t", "ext_HAR_gauss", "ext_HAR_t"]


def logloss(y, p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def brier(y, p):
    return float(np.mean((p - y) ** 2))


def summary(rows: pd.DataFrame, cols=MODEL_COLS) -> pd.DataFrame:
    recs = []
    for W, g in rows.groupby("window"):
        for c in cols:
            recs.append({"window": f"{W}m", "model": c, "n": len(g),
                         "logloss": logloss(g.y, g[c]), "brier": brier(g.y, g[c])})
    t = pd.DataFrame(recs)
    base = t[t.model == "naive_gauss"].set_index("window")["logloss"]
    t["logloss_vs_naive_%"] = 100 * (t["logloss"] / t["window"].map(base) - 1)
    return t


def by_tau(rows: pd.DataFrame, cols=MODEL_COLS) -> pd.DataFrame:
    return rows.groupby(["window", "tau"]).apply(
        lambda g: pd.Series({c: logloss(g.y, g[c]) for c in cols}), include_groups=False)


def reliability(rows: pd.DataFrame, col: str, bins: int = 20) -> pd.DataFrame:
    edges = np.linspace(0, 1, bins + 1)
    k = np.clip(np.digitize(rows[col].values, edges) - 1, 0, bins - 1)
    g = pd.DataFrame({"k": k, "p": rows[col].values, "y": rows.y.values}).groupby("k")
    return pd.DataFrame({"p_mean": g.p.mean(), "y_mean": g.y.mean(), "n": g.size()})


def hypothetical_vs_market(rows: pd.DataFrame, model_col: str, market_col: str,
                           min_edge: float = 0.02, spread: float = 0.01,
                           fee_rate: float = 0.07, fee_exp: float = 1.0) -> pd.DataFrame:
    """Hypothetical: a counterparty quotes `market_col` +/- spread/2; we take when
    model value beats ask + fee by `min_edge`. One share per signal, held to settlement.
    This only quantifies the model's value over a *simpler* model. Real Polymarket
    makers are faster and better informed; do not read this as expected profit.
    """
    p, q, y = rows[model_col].values, rows[market_col].values, rows.y.values
    ask_up = np.clip(q + spread / 2, 0.01, 0.99)
    ask_dn = np.clip(1 - q + spread / 2, 0.01, 0.99)
    cost_up = ask_up + taker_fee_per_share(ask_up, fee_rate, fee_exp)
    cost_dn = ask_dn + taker_fee_per_share(ask_dn, fee_rate, fee_exp)
    e_up, e_dn = p - cost_up, (1 - p) - cost_dn
    buy_up = (e_up >= min_edge) & (e_up >= e_dn)
    buy_dn = (e_dn >= min_edge) & ~buy_up
    pnl = np.where(buy_up, y - cost_up, 0.0) + np.where(buy_dn, (1 - y) - cost_dn, 0.0)
    cost = np.where(buy_up, cost_up, 0.0) + np.where(buy_dn, cost_dn, 0.0)
    traded = buy_up | buy_dn
    return pd.DataFrame({"time": rows.time, "window": rows.window, "tau": rows.tau,
                         "traded": traded, "pnl": pnl, "cost": cost,
                         "edge": np.where(buy_up, e_up, np.where(buy_dn, e_dn, np.nan))})
