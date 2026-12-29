"""Out-of-sample check of the edge-study rules, frozen, on days the study never saw.

The edge study (scripts/edge_study.py, reports/edge_study.md) picked its rules on
2026-11-13 14:30 -> 2026-11-27 14:30 UTC, trying many configurations. This script
applies those rules *as they were written down*, with no refitting at all, to the
days after:

    validation   2026-12-14 14:30 -> 2026-12-21 14:30 UTC   (7 days, this script)
    final test   from 2026-12-21 14:30 UTC                   (reserved: archive it, do not look)

Same data and method as the edge study (Gamma, CLOB price history, Binance klines; ask =
mid + half_spread, $100 per signal and minute, held to resolution). Read-only public
endpoints only; nothing here signs or sends orders. Hypothesis, not proof of profit:
there is no historical bid/ask or depth, so fills are optimistic in thin books.

    python -X utf8 scripts/holdout.py fetch      # ~20-30 min the first time, cached in data/holdout_cache/
    python -X utf8 scripts/holdout.py analyze    # -> reports/holdout.md + reports/holdout/*.csv
"""
from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

import edge_study as es  # noqa: E402

es.CACHE = ROOT / "data" / "holdout_cache"     # separate from the study's cache: no mixing of days
REPORT = ROOT / "reports" / "holdout.md"
CSV_DIR = ROOT / "reports" / "holdout"

STUDY = (1794580200, 1795789800)       # 2026-11-13 14:30 -> 2026-11-27 14:30 UTC (rules chosen here)
VALID = (1797258600, 1797863400)       # 2026-12-14 14:30 -> 2026-12-21 14:30 UTC (this check)
# 2026-11-27 -> 12-14 is out of sample too, but Polymarket only keeps 1-minute history for ~7 days
# (the old CLOB endpoint was retired): for those days only 5-minute buckets remain, which give no
# usable sample in 5m markets. The final test has to be days archived from now on (see `archive`).
FINAL = (1797863400, None)             # from 2026-12-21 14:30 UTC: reserved, archive within 7 days
# extra check for 15m markets only: the 17 days in between, from the 5-minute buckets that remain
COARSE = (1795789800, 1797258600)      # 2026-11-27 14:30 -> 2026-12-14 14:30 UTC
CACHE_1M = ROOT / "data" / "holdout_cache"
CACHE_5M = ROOT / "data" / "holdout_cache_5min"   # own prices; events and Binance shared with CACHE_1M


def use_coarse():
    es.CACHE, es.PRICE_BUCKET = CACHE_5M, 300
    (CACHE_5M / "prices").mkdir(parents=True, exist_ok=True)
    for d in ("events", "binance1m", "binance1s"):
        link = CACHE_5M / d
        if not link.exists():
            link.symlink_to(CACHE_1M / d, target_is_directory=True)


def fetch(rng=VALID):
    t0, t1 = rng
    th = threading.Thread(target=es.fetch_polymarket, args=(t0, t1))
    th.start()
    es.fetch_binance(t0, t1)
    th.join()


def archive(days: float = 7):
    """Save the 1-minute history of the last `days` days to data/archive/ before Polymarket drops it.
    Download only: it computes nothing and prints no result, so the final-test days stay unseen.
    `.github/workflows/archive.yml` runs it twice a week."""
    import time
    es.CACHE = ROOT / "data" / "archive"
    t1 = int((time.time() - 1800) // es.BLOCK * es.BLOCK)
    t0 = max(t1 - int(days * es.DAY) // es.BLOCK * es.BLOCK, FINAL[0])
    if t0 >= t1:
        print("nothing to archive yet")
        return
    print(f"archiving {ts(t0)} -> {ts(t1)} UTC into {es.CACHE}", flush=True)
    es.fetch_polymarket(t0, t1)        # first, and on its own: this is what expires
    blocks = [es.CACHE / "prices" / f"{b}.json" for b in range(t0, t1, es.BLOCK)]
    n = sum(p.exists() and '"p"' in p.read_text() for p in blocks)     # with prices inside: counted, not looked at
    print(f"done: {n} blocks of 15 min archived out of {len(blocks)} (no analysis run)", flush=True)
    try:
        es.fetch_binance(t0, t1)
    except RuntimeError as e:          # from some countries Binance does not answer; its candles can wait
        print(f"Binance is left for another day, its candles do not expire: {e}", flush=True)
    if n < 0.95 * len(blocks):
        sys.exit("too many blocks are missing: run it again before they expire")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "analyze", "all", "fetch15", "analyze15", "archive"])
    ap.add_argument("--days", type=float, default=7, help="archive: how many days back from now (1-min data lasts ~7)")
    a = ap.parse_args()
    if a.cmd == "archive":
        archive(a.days)
        return
    if a.cmd in ("fetch", "all"):
        fetch()
    if a.cmd in ("analyze", "all"):
        analyze()
    if a.cmd in ("fetch15", "analyze15"):
        use_coarse()
        if a.cmd == "fetch15":
            fetch(COARSE)
        else:
            analyze(COARSE, ROOT / "reports" / "holdout_15m.md", ROOT / "reports" / "holdout_15m", windows=("15m",))


# --------------------------------------------------------------------------- frozen rules
LAM = 0.75      # Student-t scale x0.75: the value the study recommended and `paper --scale` uses
W_BLEND = 0.30  # blend weight the study quoted for rule F
STAKE = 100.0
PAPER_TAU = {"5m": (60, 240), "15m": (60, 360)}          # volstack paper defaults (__main__.py)
PAPER_GROUPS = ["btc 5m", "eth 5m", "sol 5m", "xrp 5m", "eth 15m", "sol 15m", "xrp 15m"]  # no BTC 15m
LIQUID = ["btc 5m", "eth 5m"]                              # the study's "BTC 5m first, then ETH 5m"

# name, prob column, ask range, min_edge, max tau (s), groups (None = all), per-window tau ranges
RULES = [
    ("A", "actual S−10s, ask todo, edge≥0.03", "p_model_l", (0.03, 0.97), 0.03, 840, None, None),
    ("B", "actual S−10s, ask 0.30–0.85, edge≥0.05", "p_model_l", (0.30, 0.85), 0.05, 840, None, None),
    ("C", "corregido, ask 0.30–0.85, edge≥0.05", "p_resc_twl", (0.30, 0.85), 0.05, 840, None, None),
    ("D", "corregido, ask 0.30–0.85, edge≥0.08", "p_resc_twl", (0.30, 0.85), 0.08, 840, None, None),
    ("E", "C con τ ≤ 6 min", "p_resc_twl", (0.30, 0.85), 0.05, 360, None, None),
    ("F", "blend w=0.3, ask 0.30–0.85, edge≥0.03", "p_blend_twl", (0.30, 0.85), 0.03, 840, None, None),
    ("P", "defaults de `paper`: D + τ 5m 60–240 s / 15m 60–360 s, sin BTC 15m", "p_resc_twl", (0.30, 0.85), 0.08,
     840, PAPER_GROUPS, PAPER_TAU),
    ("P-líq", "P solo en BTC 5m y ETH 5m (liquidez)", "p_resc_twl", (0.30, 0.85), 0.08, 840, LIQUID, PAPER_TAU),
]
# what the study reported for "todos", hs 0.01 (reports/edge_study.md, table 3a): 2nd half / 14 days cross-fit
STUDY_SAID = {"A": ("−8.2 % [−12, −4]", "−5.1 % [−8, −2]"), "B": ("+2.5 % [−1, +6]", "+2.8 % [+1, +5]"),
              "C": ("+5.3 % [+3, +8]", "+8.5 % [+7, +10]"), "D": ("+10.2 % [+6, +14]", "+13.7 % [+11, +16]"),
              "E": ("+7.1 % [+4, +10]", "+9.2 % [+7, +11]"), "F": ("+22 % [+9, +35] (pocas)", "–"),
              "P": ("no evaluada", "no evaluada"), "P-líq": ("no evaluada", "no evaluada")}


def add_frozen(obs: pd.DataFrame, t0: int = VALID[0]) -> None:
    from scipy import stats
    obs["p_resc_twl"] = stats.t.sf(obs["z_twl"].values / LAM, obs["nu"].values)
    obs["p_blend_twl"] = es.sigm(W_BLEND * es.logit(obs["p_model_twl"]) + (1 - W_BLEND) * es.logit(obs["mid"]))
    obs["half"] = 0  # es.simulate copies this column; there are no halves here
    obs["day"] = (obs["start"] - t0) // 86400   # 24-h days aligned to the range start (14:30 UTC)
    obs["hour"] = obs["start"] // 3600


def run_rule(obs: pd.DataFrame, rule, hs: float = 0.01) -> pd.DataFrame:
    _, _, prob, (lo, hi), me, tmax, groups, taus = rule
    d = obs[obs.tau <= tmax]
    if groups is not None:
        d = d[d.group.isin(groups)]
    if taus is not None:
        keep = np.zeros(len(d), bool)
        for w, (a, b) in taus.items():
            keep |= ((d.window == w) & (d.tau >= a) & (d.tau <= b)).values
        d = d[keep]
    t = es.simulate(d, prob, hs, me, lo, hi, stake=STAKE)
    if len(t):
        t = t.join(obs[["start", "day", "hour"]], how="left")
    return t


def boot(t: pd.DataFrame, by: str, B: int = 2000, seed: int = 1) -> tuple[float, float, float]:
    """90 % interval of P&L per $ and P(ROI <= 0), resampling whole clusters (market, hour or day)."""
    if t.empty:
        return np.nan, np.nan, np.nan
    g = t.groupby(by)[["pnl", "stake"]].sum().values
    rng = np.random.default_rng(seed)
    i = rng.integers(0, len(g), size=(B, len(g)), dtype=np.int32)
    roi = g[i, 0].sum(1) / g[i, 1].sum(1)
    return float(np.quantile(roi, .05)), float(np.quantile(roi, .95)), float((roi <= 0).mean())


def summ(t: pd.DataFrame) -> dict:
    if t.empty:
        return {"n": 0, "mercados": 0, "P&L $": 0.0, "P&L/$": np.nan, "IC90 mercado": "–", "IC90 hora": "–",
                "P(ROI≤0) hora": np.nan, "acierto": np.nan, "esperado": np.nan, "real/esperado": np.nan}
    roi = t.pnl.sum() / t.stake.sum()
    esp = float((t.edge / t.cost).mean())
    m = boot(t, "slug")
    h = boot(t, "hour")
    return {"n": len(t), "mercados": t.slug.nunique(), "P&L $": float(t.pnl.sum()), "P&L/$": float(roi),
            "IC90 mercado": es.ci_str(m[0], m[1]), "IC90 hora": es.ci_str(h[0], h[1]), "P(ROI≤0) hora": h[2],
            "acierto": float(t.win.mean()), "esperado": esp, "real/esperado": float(roi / esp) if esp else np.nan}


def risk(t: pd.DataFrame, t0: int, t1: int) -> dict:
    days = range((t1 - t0) // 86400)
    if t.empty:
        return {"días": len(days)}
    # every buy settles at its window's end: order the P&L by settlement time for the equity curve
    W = t.window.astype(str).map({"5m": 300, "15m": 900}).values
    eq = t.assign(settle=t.start.values + W).sort_values("settle")
    cum = eq.pnl.cumsum().values
    dd = float((np.maximum.accumulate(np.maximum(cum, 0)) - cum).max())
    daily = t.groupby("day").pnl.sum().reindex(days, fill_value=0.0)
    neg = (daily < 0).astype(int).values
    run = best = 0
    for x in neg:
        run = run + 1 if x else 0
        best = max(best, run)
    best_day = daily.idxmax()
    rest = t[t.day != best_day]
    return {"días": len(days), "op/día": len(t) / len(days), "$ apostado/día": t.stake.sum() / len(days),
            "P&L/$": float(t.pnl.sum() / t.stake.sum()),
            "P&L/$ sin el mejor día": float(rest.pnl.sum() / rest.stake.sum()) if len(rest) else np.nan,
            "P&L/día medio $": float(daily.mean()), "peor día $": float(daily.min()), "mejor día $": float(daily.max()),
            "% días > 0": float((daily > 0).mean()), "racha días < 0": best, "máx. drawdown $": dd,
            "drawdown / P&L total": dd / t.pnl.sum() if t.pnl.sum() > 0 else np.nan}


OFFSETS = (-30, -20, -10, 0, 10, 20, 30, 40, 50, 60, 70)


def alignment(t0: int, t1: int) -> pd.DataFrame:
    """At which instant does the v2 bucket price stamped t carry its information? Correlation of the
    model's logit (S at t + d) with the market's logit, raw timestamps. Peak = information time."""
    pkl = es.CACHE / f"align_{t0}_{t1}.pkl"
    if pkl.exists():
        o = pd.read_pickle(pkl)
    else:
        o, _ = es.build_dataset(t0, t1, offsets=tuple(x for x in OFFSETS if x), t_shift=0)
        o = o[["mid", "p_model"] + [f"p_model{x:+d}" for x in OFFSETS if x]]
        pd.to_pickle(o, pkl)
    rows = []
    for d in OFFSETS:
        col = "p_model" if d == 0 else f"p_model{d:+d}"
        rows.append({"S en t + d (s)": d, "corr(logit modelo, logit mercado)":
                     float(np.corrcoef(es.logit(o[col]), es.logit(o.mid))[0, 1])})
    return pd.DataFrame(rows)


def analyze(rng=VALID, report=REPORT, csv_dir=CSV_DIR, windows=None):
    t0, t1 = rng
    CSV_DIR = csv_dir  # noqa: N806
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    al = alignment(t0, t1)
    d_star = int(al.loc[al.iloc[:, 1].idxmax(), "S en t + d (s)"])
    # same convention as the study: the sample is seen S_LAG (10 s) after its information time,
    # so S_lag = S(t + d*) and tau is counted from t + d* + 10
    shift = d_star + es.S_LAG
    print(f"[align] information time = stamp {d_star:+d} s -> t_shift {shift:+d} s", flush=True)
    pkl = es.CACHE / f"obs_{t0}_{t1}_shift{shift}.pkl"
    if pkl.exists():
        obs, mk = pd.read_pickle(pkl)
    else:
        obs, mk = es.build_dataset(t0, t1, t_shift=shift)
        pd.to_pickle((obs, mk), pkl)
    assert obs.start.min() >= t0 and obs.start.max() < t1, "validation rows outside the window"
    if windows:
        obs = obs[obs.window.isin(windows)].reset_index(drop=True)
        mk = mk[mk.window.isin(windows)].reset_index(drop=True)
    assert obs.start.max() < FINAL[0], "reserved final-test days leaked in"
    assert np.isfinite(mk.up_won).mean() > 0.95, "too many unresolved markets"
    obs["group"] = obs.asset + " " + obs.window
    mk["group"] = mk.asset + " " + mk.window
    add_frozen(obs, t0)
    c = {"t0": t0, "t1": t1, "n_obs": len(obs), "n_mk": int(np.isfinite(mk.up_won).sum()), "align": al,
         "d_star": d_star, "shift": shift, "report": report, "bucket": es.PRICE_BUCKET, "windows": windows}

    # ---- coverage and fees
    cov = []
    for g in es.GROUPS:
        a, b = mk[mk.group == g], obs[obs.group == g]
        if a.empty:
            continue
        cov.append({"grupo": g, "mercados": len(a), "resueltos": int(np.isfinite(a.up_won).sum()),
                    "con precio": b.slug.nunique(), "obs": len(b), "% Up": a.up_won.mean(),
                    "fee rate": ", ".join(f"{x:.3f}" for x in sorted(a.fee.unique())),
                    "volumen mediano $": a.volume.median()})
    c["cov"] = pd.DataFrame(cov)
    bas = []
    mk_ok = mk[np.isfinite(mk.up_won)]
    for a in es.ASSETS:
        d = mk_ok[mk_ok.asset == a]
        bas.append({"activo": a, "n": len(d),
                    "proxy=oficial (spot/open)": float(((d.s_end_b >= d.k_b).astype(float) == d.up_won).mean()),
                    "proxy=oficial (TWAP)": float(((d.s_end_tw >= d.k_tw).astype(float) == d.up_won).mean())})
    c["bas"] = pd.DataFrame(bas)

    # ---- calibration (diagnostic: lambda / w refitted here only to see if the frozen values still hold)
    cal = []
    for g in ["5m", "15m", "TODOS"]:
        d = obs if g == "TODOS" else obs[obs.window == g]
        if d.empty:
            continue
        cal.append({"ventana": g, "n": len(d), "LL mercado": es.logloss(d.mid, d.y),
                    "LL modelo S−10s": es.logloss(d.p_model_l, d.y), "LL K-TWAP S−10s": es.logloss(d.p_model_twl, d.y),
                    "LL corregido (λ 0.75)": es.logloss(d.p_resc_twl, d.y), "LL blend w 0.3": es.logloss(d.p_blend_twl, d.y),
                    "λ óptimo aquí": es.fit_lambda(d.z_twl.values, d.nu.values, d.y.values),
                    "w óptimo aquí": es.fit_w(d.p_model_twl, d.mid, d.y)})
    c["cal"] = pd.DataFrame(cal)
    c["off"] = c["align"]

    # ---- frozen rules, hs 0.01
    rows, by_group, keep = [], [], {}
    for rule in RULES:
        t = run_rule(obs, rule)
        keep[rule[0]] = t
        s = summ(t)
        rows.append({"regla": f"{rule[0]} · {rule[1]}", "estudio 2ª mitad": STUDY_SAID[rule[0]][0],
                     "estudio cross-fit": STUDY_SAID[rule[0]][1], **s})
        for g in es.GROUPS:
            tg = t[t.group == g] if len(t) else t
            if len(tg):
                by_group.append({"regla": rule[0], "grupo": g, **summ(tg)})
        print(f"[rule] {rule[0]}: n={s['n']} roi={s['P&L/$']}", flush=True)
    c["rules"] = pd.DataFrame(rows)
    c["by_group"] = pd.DataFrame(by_group)

    # ---- where D / P win or lose
    t = keep["D"].copy()
    t["ask_b"] = pd.cut(t.ask, [0.30, 0.45, 0.6, 0.75, 0.8501], right=False, labels=["0.30-0.45", "0.45-0.60", "0.60-0.75", "0.75-0.85"])
    t["tau_b"] = pd.cut(t.tau, es.TAU_BINS, labels=es.TAU_LAB)
    t["edge_b"] = pd.cut(t.edge, [0.08, 0.12, 0.2, 1.0], right=False, labels=["0.08-0.12", "0.12-0.20", "≥0.20"])
    wh = []
    for key, lab in (("ask_b", "ask"), ("tau_b", "τ (min)"), ("edge_b", "edge esperado")):
        for (w, b), g in t.groupby(["window", key], observed=True):
            wh.append({"corte": lab, "ventana": w, "tramo": b, **summ(g)})
    c["where"] = pd.DataFrame(wh)

    # ---- risk, per week, stress
    rk, wk, st = [], [], []
    for name in ("D", "P", "P-líq"):
        t = keep[name]
        rk.append({"regla": name, **risk(t, t0, t1)})
        if len(t):
            for dd, g in t.groupby("day"):
                wk.append({"regla": name, "día (desde 14:30 UTC)": ts(t0 + 86400 * int(dd))[:10], **summ(g)})
    for name in ("D", "P", "P-líq"):
        rule = next(r for r in RULES if r[0] == name)
        for hs in (0.005, 0.01, 0.02, 0.03):
            st.append({"regla": name, "prueba": f"ask = mid + {hs}", **summ(run_rule(obs, rule, hs))})
        t = keep[name]
        if len(t):  # one buy per market (first signal) instead of one per signal and minute
            first = t.sort_values("tau", ascending=False).groupby("slug").head(1)
            st.append({"regla": name, "prueba": "1 compra por mercado (la 1ª señal)", **summ(first)})
            fee2 = t.copy()   # fee x2 on every market
            rate = obs.loc[fee2.index, "fee"].values * 2
            c2 = fee2.ask + rate * fee2.ask * (1 - fee2.ask)
            fee2["pnl"] = STAKE / c2 * fee2.win - STAKE
            st.append({"regla": name, "prueba": "comisión × 2 (mismas entradas)", **summ(fee2)})
    c["risk"], c["week"], c["stress"] = pd.DataFrame(rk), pd.DataFrame(wk), pd.DataFrame(st)

    for k in ("cov", "bas", "cal", "off", "rules", "by_group", "where", "risk", "week", "stress"):
        c[k].to_csv(CSV_DIR / f"{k}.csv", index=False)
    for name in ("D", "P"):
        d = keep[name].groupby("day").pnl.sum().reindex(range((t1 - t0) // 86400), fill_value=0.0)
        d.index = [ts(t0 + 86400 * i) for i in d.index]
        d.rename("P&L $").to_csv(CSV_DIR / f"daily_{name}.csv")
    write_report(c)
    print(f"report -> {report}", flush=True)
    return c, obs, keep


def ts(t) -> str:
    return pd.Timestamp(t, unit="s").strftime("%Y-%m-%d %H:%M")


def write_report(c: dict):
    p1 = lambda v: f"{100 * v:.1f}%"  # noqa: E731
    fm = {"P&L $": es.usd, "P&L/$": es.pct, "acierto": p1, "esperado": es.pct, "real/esperado": lambda v: f"{v:.2f}",
          "P(ROI≤0) hora": lambda v: f"{v:.3f}"}
    rf = {"P&L/$": es.pct, "P&L/$ sin el mejor día": es.pct, "op/día": lambda v: f"{v:.0f}", "$ apostado/día": lambda v: f"{v:,.0f}", "P&L/día medio $": es.usd,
          "peor día $": es.usd, "mejor día $": es.usd, "% días > 0": p1, "máx. drawdown $": lambda v: f"{v:,.0f}",
          "drawdown / P&L total": lambda v: f"{v:.2f}"}
    coarse = c["bucket"] != 60
    L = ["# Validación fuera de muestra de las reglas del estudio de edge"
         + (" — solo mercados de 15 min, velas de 5 min\n" if coarse else "\n"),
         f"Generado por `scripts/holdout.py`. Mercados que empiezan entre **{ts(c['t0'])}** y **{ts(c['t1'])} UTC** "
         f"({(c['t1'] - c['t0']) // 86400} días, {c['n_mk']:,} mercados resueltos, {c['n_obs']:,} observaciones "
         f"mercado×minuto). El estudio eligió sus reglas con {ts(STUDY[0])} → {ts(STUDY[1])} UTC; aquí se aplican "
         f"**congeladas**: λ = {LAM}, w = {W_BLEND}, mismos umbrales, nada reajustado. Los días entre medias (27 nov → "
         "14 dic) también son nuevos, pero Polymarket ya solo guarda velas de 5 min de ellos (el historial de 1 min "
         f"dura ~7 días): no sirven para mercados de 5 min. Desde {ts(FINAL[0])} UTC queda **reservado como prueba "
         "final**, que hay que ir archivando antes de que caduque.\n"
         + ("\n> **Comprobación secundaria**: los 17 días entre el estudio y la validación principal, de los que "
            "Polymarket solo guarda velas de 5 min. Da 2 muestras por mercado de 15 min (τ ≈ 10 y 5 min) y ninguna "
            "útil en los de 5 min. Sirve para decidir sobre los 15m; la validación principal es `reports/holdout.md`.\n"
            if coarse else ""),
         "<!--CONCLUSIONES-->\n",
         "## Método\n",
         "Igual que `scripts/edge_study.py` (mismas funciones), con una diferencia obligada: el endpoint de historial "
         "del CLOB que usó el estudio está retirado (HTTP 410) y aquí el mid sale de `data-api.polymarket.com/v2/"
         f"prices-history`, velas de {c['bucket'] // 60} min selladas al inicio de la vela. Su instante de información se mide (sección 5: "
         f"máxima correlación con S en la marca {c['d_star']:+d} s) y se aplica la convención del estudio: la muestra se "
         f"ve 10 s después de su información (marca {c['shift']:+d} s), S = Binance en ese instante de información y τ "
         "contado desde que se ve. K = media de Binance 1 s en [inicio−64 s, inicio−4 s), ask = mid + 0.01, "
         "comisión del propio mercado, $100 por señal y minuto, a vencimiento. *IC90 mercado* = bootstrap por mercado "
         "(como el estudio); *IC90 hora* = bootstrap por hora de inicio, que agrupa los mercados de los 4 activos que se "
         "mueven juntos y es el intervalo honesto. *P(ROI≤0) hora* = fracción de remuestreos por hora con ROI ≤ 0. "
         "*real/esperado* = P&L/$ realizado entre el que esperaba el modelo.\n",
         "**Cobertura**\n", es.md_table(c["cov"], {"% Up": p1, "volumen mediano $": lambda v: f"{v:,.0f}"}),
         "\n**¿El signo de Binance reproduce el resultado oficial?**\n",
         es.md_table(c["bas"], {"proxy=oficial (spot/open)": p1, "proxy=oficial (TWAP)": p1}),
         "\n## 1. Reglas congeladas (todos los grupos de cada regla juntos)\n",
         es.md_table(c["rules"], fm),
         "\n**Por grupo**\n", es.md_table(c["by_group"], fm),
         "\n## 2. Dónde gana o pierde la regla D\n", es.md_table(c["where"], fm),
         "\n## 3. Riesgo con $100 por señal\n", es.md_table(c["risk"], rf),
         "\n**Por día**\n", es.md_table(c["week"], fm),
         "\n## 4. Pruebas de estrés (mismas reglas)\n",
         "El ask real en libros finos suele estar más lejos que mid + 0.01; *1 compra por mercado* quita el apilado de "
         "señales del mismo mercado (con $100 por minuto, un mercado con 4 señales lleva $400).\n",
         es.md_table(c["stress"], fm),
         "\n## 5. Calibración (diagnóstico)\n",
         "λ y w se reajustan aquí **solo para ver si los valores congelados siguen valiendo**; las reglas de arriba no "
         "los usan.\n",
         es.md_table(c["cal"], {k: (lambda v: f"{v:.4f}") for k in c["cal"].columns if k.startswith("LL")}
                     | {"λ óptimo aquí": lambda v: f"{v:.2f}", "w óptimo aquí": lambda v: f"{v:.2f}"}),
         "\n**Alineación temporal del precio v2** (marcas sin desplazar): correlación del logit del modelo con S en "
         "marca + d frente al logit del mercado. El máximo es el instante del que es la información del precio.\n",
         es.md_table(c["off"], {"corr(logit modelo, logit mercado)": lambda v: f"{v:.4f}"}),
         "\nCSV en `reports/holdout/` (`daily_D.csv`, `daily_P.csv` = P&L por día).\n"]
    text = "\n".join(L) + "\n"
    a, b = "<!--CONCLUSIONES-->", "<!--/CONCLUSIONES-->"
    if c["report"].exists():
        old = c["report"].read_text(encoding="utf-8")
        if a in old and b in old:
            text = text.replace(a, old[old.index(a):old.index(b) + len(b)], 1)
    report = c["report"]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
