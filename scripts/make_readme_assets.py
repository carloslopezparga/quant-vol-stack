"""Regenerate the README images: the trading-terminal SVGs (make_terminal_assets.py)
and the backtest charts from reports/backtest.pkl
(created by `python -m volstack backtest`).

    python scripts/make_readme_assets.py
"""
import pickle
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from volstack import backtest as bt  # noqa: E402

OUT = ROOT / "docs" / "assets"
BG, PANEL, GRID = "#0B0F14", "#0B0F14", "#18202A"
TEXT, TEXT2, ACCENT = "#E6EDF3", "#8B949E", "#3FB950"


def style(ax, title, xl, yl):
    ax.set_facecolor(PANEL)
    ax.set_title(title, loc="left", color=TEXT, fontsize=12, pad=12)
    ax.set_xlabel(xl, color=TEXT2, fontsize=10)
    ax.set_ylabel(yl, color=TEXT2, fontsize=10)
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#222B36")
    ax.tick_params(colors=TEXT2, labelsize=9)


def charts():
    plt.rcParams["font.family"] = "monospace"
    res = pickle.load(open(ROOT / "reports" / "backtest.pkl", "rb"))
    rows = res.rows
    tau = bt.by_tau(rows).loc[15]
    series = [("ewma_gauss", "EWMA vol + normal", TEXT2), ("ext_HAR_gauss", "HAR + normal", "#58A6FF"),
              ("tweet_HAR_t", "HAR(1,5,15) + Student-t", ACCENT), ("ext_HAR_t", "extended HAR + Student-t", "#E3B341")]
    fig, ax = plt.subplots(figsize=(9, 4.2), facecolor=BG)
    for col, lab, c in series:
        imp = 100 * (1 - tau[col] / tau["naive_gauss"])
        ax.plot(tau.index, imp, color=c, lw=2.2, marker="o", ms=4, label=lab)
    ax.axhline(0, color="#222B36", lw=1)
    style(ax, "Out-of-sample log-loss improvement vs. constant-vol normal (15-min markets)",
          "minutes left to settlement", "improvement (%)")
    leg = ax.legend(frameon=False, fontsize=9, loc="upper right")
    for t in leg.get_texts():
        t.set_color(TEXT)
    fig.savefig(OUT / "logloss_by_tau.png", dpi=160, bbox_inches="tight", facecolor=BG)
    plt.close(fig)

    g = rows[rows.window == 15]
    fig, ax = plt.subplots(figsize=(4.8, 4.2), facecolor=BG)
    ax.plot([0, 1], [0, 1], color="#222B36", lw=1, ls="--")
    for col, lab, c in [("naive_gauss", "constant-vol normal", TEXT2), ("tweet_HAR_t", "HAR(1,5,15) + Student-t", ACCENT)]:
        r = bt.reliability(g, col, bins=20)
        r = r[r.n > 200]
        ax.plot(r.p_mean, r.y_mean, color=c, lw=2.2, marker="o", ms=4, label=lab)
    style(ax, "Calibration (15-min, out of sample)", "predicted P(Up)", "observed frequency")
    leg = ax.legend(frameon=False, fontsize=9, loc="upper left")
    for t in leg.get_texts():
        t.set_color(TEXT)
    fig.savefig(OUT / "calibration.png", dpi=160, bbox_inches="tight", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    import make_terminal_assets  # banner, KPI strip, results board, pipeline graph

    make_terminal_assets.main()
    charts()
    print("written:", sorted(p.name for p in OUT.iterdir()))
