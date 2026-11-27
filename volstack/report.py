"""Static HTML report for the walk-forward backtest (matplotlib PNGs + tables)."""
from __future__ import annotations

import base64
import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import backtest as bt  # noqa: E402
from .fees import taker_fee_per_share  # noqa: E402

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
LABEL = {"naive_gauss": "Ingenuo (vol 30 días, normal)", "ewma_gauss": "EWMA (normal)",
         "tweet_HAR_t": "HAR(1,5,15) + t  [el del tweet]", "ext_HAR_gauss": "HAR ampliado + normal",
         "ext_HAR_t": "HAR ampliado + t"}
COLOR = {"ewma_gauss": SERIES[0], "tweet_HAR_t": SERIES[1], "ext_HAR_gauss": SERIES[2],
         "ext_HAR_t": SERIES[6], "naive_gauss": TEXT2}


def _style(ax, title, xlabel, ylabel):
    ax.set_title(title, loc="left", fontsize=11, color=TEXT, pad=10)
    ax.set_xlabel(xlabel, color=TEXT2, fontsize=9)
    ax.set_ylabel(ylabel, color=TEXT2, fontsize=9)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(colors=TEXT2, labelsize=8)


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def _table(df: pd.DataFrame, fmt: dict | None = None) -> str:
    fmt = fmt or {}
    head = "".join(f"<th>{c}</th>" for c in df.columns)
    body = ""
    for _, r in df.iterrows():
        cells = "".join(f"<td>{fmt.get(c, '{}').format(v)}</td>" for c, v in r.items())
        body += f"<tr>{cells}</tr>"
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def build_report(res: bt.BacktestResult, out_path: str) -> str:
    rows = res.rows
    summ = bt.summary(rows)
    tau = bt.by_tau(rows)
    figs = {}

    # 1) log-loss improvement vs naive, by minutes left
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    for ax, W in zip(axes, (15, 5)):
        t = tau.loc[W]
        for c in ["ewma_gauss", "tweet_HAR_t", "ext_HAR_gauss", "ext_HAR_t"]:
            imp = 100 * (1 - t[c] / t["naive_gauss"])
            ax.plot(t.index, imp, color=COLOR[c], lw=2, marker="o", ms=4, label=LABEL[c])
        ax.axhline(0, color="#999999", lw=1)
        _style(ax, f"Mercados de {W} min", "minutos que faltan para el cierre", "mejora de log loss vs ingenuo (%)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, frameon=False, fontsize=8, loc="lower center", ncol=4, bbox_to_anchor=(0.5, -0.13))
    figs["tau"] = _png(fig)

    # 2) reliability (15m)
    g15 = rows[rows.window == 15]
    fig, ax = plt.subplots(figsize=(5.2, 4.6))
    ax.plot([0, 1], [0, 1], color="#999999", lw=1, ls="--")
    for c in ["naive_gauss", "ext_HAR_t"]:
        r = bt.reliability(g15, c, bins=20)
        r = r[r.n > 200]
        ax.plot(r.p_mean, r.y_mean, color=COLOR[c], lw=2, marker="o", ms=4, label=LABEL[c])
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    _style(ax, "Calibración (15 min, fuera de muestra)", "probabilidad que da el modelo", "frecuencia real de Up")
    figs["rel"] = _png(fig)

    # 3) fee curve
    p = np.linspace(0.02, 0.98, 97)
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    ax.plot(p, 100 * taker_fee_per_share(p), color=SERIES[0], lw=2)
    _style(ax, "Comisión taker por acción (cripto, 0,07·p·(1−p))", "precio de la acción", "céntimos por acción")
    ax.annotate("máximo: 1,75 c a 0,50 (3,5 % del precio)", (0.5, 1.75), xytext=(0.5, 0.45), fontsize=8,
                color=TEXT2, ha="center")
    figs["fee"] = _png(fig)

    # 4) hypothetical vs a naive-model market
    hyp = {}
    fig, ax = plt.subplots(figsize=(11, 3.6))
    for c in ["tweet_HAR_t", "ext_HAR_t"]:
        h = bt.hypothetical_vs_market(g15, c, "ewma_gauss", min_edge=0.03, spread=0.02)
        tr = h[h.traded].sort_values("time")
        hyp[c] = tr
        ax.plot(tr.time, tr.pnl.cumsum(), color=COLOR[c], lw=2, label=LABEL[c])
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    _style(ax, "HIPOTÉTICO: 1 acción por señal contra un mercado que cotiza con EWMA ± 1 c (15 min)",
           "", "P&L acumulado ($ por acción)")
    figs["hyp"] = _png(fig)

    # 5) coefficient stability (tweet spec, tau = 5)
    months = sorted(res.fits)
    coefs = np.array([res.fits[mo]["tweet_HAR_t"]["har"]["coefs"]["5"][1:4] for mo in months])
    fig, ax = plt.subplots(figsize=(5.6, 3.6))
    x = pd.to_datetime(months)
    for j, (lab, col) in enumerate(zip(["β1 (RV 1 min)", "β5 (RV 5 min)", "β15 (RV 15 min)"], SERIES[:3])):
        ax.plot(x, coefs[:, j], color=col, lw=2, marker="o", ms=3, label=lab)
    ax.legend(frameon=False, fontsize=8, loc="center right")
    _style(ax, "Coeficientes HAR del tweet, horizonte 5 min", "reajuste mensual", "coeficiente")
    import matplotlib.dates as mdates
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 4, 7, 10)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
    figs["coef"] = _png(fig)

    nu_rows = []
    last = res.fits[months[-1]]["ext_HAR_t"]
    for k in ("1", "3", "5", "10", "14"):
        nu_rows.append({"minutos": k, "ν (colas)": last["tcal"]["nu"][k], "c (escala)": last["tcal"]["c"][k],
                        "R² HAR": last["har"]["r2"][k]})

    s = summ.copy()
    s["model"] = s["model"].map(LABEL)
    s = s.rename(columns={"window": "mercado", "model": "modelo", "n": "decisiones",
                          "logloss_vs_naive_%": "log loss vs ingenuo"})
    hyp_rows = []
    for c, tr in hyp.items():
        hyp_rows.append({"modelo": LABEL[c], "operaciones": len(tr), "% ganadoras": (tr.pnl > 0).mean(),
                         "edge medio esperado": tr.edge.mean(), "P&L medio / acción": tr.pnl.mean(),
                         "ROI sobre coste": tr.pnl.sum() / tr.cost.sum()})

    span = f"{rows.time.min():%d %b %Y} → {rows.time.max():%d %b %Y}"
    html = f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<title>Backtest HAR + Student-t — BTC Up/Down</title>
<style>
body{{font-family:-apple-system,Segoe UI,Roboto,sans-serif;color:{TEXT};max-width:1100px;margin:32px auto;padding:0 20px;line-height:1.5}}
h1{{font-size:22px;margin-bottom:4px}} h2{{font-size:16px;margin-top:36px}} .sub{{color:{TEXT2};margin-top:0}}
table{{border-collapse:collapse;font-size:13px;margin:10px 0}} th,td{{padding:5px 10px;border-bottom:1px solid {GRID};text-align:right}}
th{{color:{TEXT2};font-weight:600}} td:first-child,th:first-child,td:nth-child(2),th:nth-child(2){{text-align:left}}
img{{max-width:100%}} .row{{display:flex;gap:24px;flex-wrap:wrap}} .note{{background:#f6f6f6;padding:12px 16px;border-radius:8px;font-size:14px}}
</style></head><body>
<h1>Backtest walk-forward: HAR + Student-t en mercados BTC Up/Down</h1>
<p class="sub">Datos reales BTC/USD (Bitstamp, 1 min), {span}. Reajuste mensual solo con datos anteriores al mes evaluado.
Cada fila es una decisión en un minuto de una ventana de 5 o 15 min; resultado = TWAP del último minuto ≥ precio de apertura.</p>
<div class="note">Qué mide esto: si las probabilidades del modelo son buenas. Qué NO mide: si ganarías dinero en Polymarket,
porque para eso hacen falta los order books históricos (comando <code>replay</code>). El P&amp;L de la sección 4 es un ejemplo
contra un rival deliberadamente simple, no una estimación de rentabilidad.</div>
<h2>1. Calidad de las probabilidades</h2>
{_table(s, {"decisiones": "{:,}", "logloss": "{:.4f}", "brier": "{:.4f}", "log loss vs ingenuo": "{:+.2f} %"})}
<img src="data:image/png;base64,{figs['tau']}">
<div class="row"><img src="data:image/png;base64,{figs['rel']}" style="max-width:520px">
<div><h2>Parámetros del último ajuste (HAR ampliado)</h2>
{_table(pd.DataFrame(nu_rows), {"ν (colas)": "{:.2f}", "c (escala)": "{:.3f}", "R² HAR": "{:.3f}"})}
<p style="font-size:13px;color:{TEXT2}">ν bajo = colas gordas (normal ≈ ∞). c &gt; 1 corrige que la varianza por rangos de 1 min infraestima la varianza real hasta la liquidación.</p></div></div>
<h2>2. Estabilidad del modelo del tweet</h2>
<img src="data:image/png;base64,{figs['coef']}" style="max-width:600px">
<h2>3. Comisiones</h2>
<img src="data:image/png;base64,{figs['fee']}" style="max-width:560px">
<h2>4. Hipotético: contra un mercado que cotiza con un modelo más simple</h2>
<div class="note">Esto solo demuestra que HAR + t valora mejor que una volatilidad EWMA con distribución normal: la normal
infravalora las colas, así que el modelo compra sobre todo el lado barato (pocas ganadoras, cada una paga mucho). En Polymarket
los creadores de mercado ya usan modelos de este tipo y feeds más rápidos, así que no esperes nada parecido. La prueba válida es
<code>replay</code> con los order books reales.</div>
<img src="data:image/png;base64,{figs['hyp']}">
{_table(pd.DataFrame(hyp_rows), {"operaciones": "{:,}", "% ganadoras": "{:.1%}", "edge medio esperado": "{:+.4f}",
                                  "P&L medio / acción": "{:+.4f}", "ROI sobre coste": "{:+.2%}"})}
</body></html>"""
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(html, encoding="utf-8")
    return out_path
