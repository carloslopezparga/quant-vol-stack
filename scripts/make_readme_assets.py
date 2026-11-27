"""Regenerate the README images (banner + backtest charts) from reports/backtest.pkl
(created by `python -m volstack backtest`).

    python scripts/make_readme_assets.py
"""
import pickle
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy import stats  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from volstack import backtest as bt  # noqa: E402

OUT = ROOT / "docs" / "assets"
BG, PANEL, GRID = "#0D1117", "#0D1117", "#21262D"
TEXT, TEXT2, ACCENT = "#E6EDF3", "#8B949E", "#3B82F6"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"


def banner():
    W, H = 1280, 360
    x = np.linspace(-5, 5, 400)
    nu = 3.8
    t = stats.t.pdf(x / np.sqrt((nu - 2) / nu), nu) / np.sqrt((nu - 2) / nu)
    g = stats.norm.pdf(x)
    x0, x1, y0, y1 = 720, 1220, 300, 70
    X = lambda v: x0 + (v + 5) / 10 * (x1 - x0)
    Y = lambda v: y0 - v / max(t.max(), g.max()) * (y0 - y1)
    k = -0.55  # ln(K/S) in sd units: S is above K, so most of the mass is "Up"
    tail = [(X(v), Y(d)) for v, d in zip(x, t) if v >= k]
    area = f"M{X(k):.1f},{y0} " + " ".join(f"L{a:.1f},{b:.1f}" for a, b in tail) + f" L{X(5):.1f},{y0} Z"
    tpath = "M" + " L".join(f"{X(v):.1f},{Y(d):.1f}" for v, d in zip(x, t))
    gpath = "M" + " L".join(f"{X(v):.1f},{Y(d):.1f}" for v, d in zip(x, g))
    p_up = stats.t.sf(k / np.sqrt((nu - 2) / nu), nu)
    grid = "".join(f'<line x1="{gx}" y1="0" x2="{gx}" y2="{H}" stroke="{GRID}" stroke-width="1"/>'
                   for gx in range(0, W, 40)) + "".join(
        f'<line x1="0" y1="{gy}" x2="{W}" y2="{gy}" stroke="{GRID}" stroke-width="1"/>' for gy in range(0, H, 40))
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="quant-vol-stack: HAR volatility and Student-t pricing for Polymarket BTC Up/Down markets">
<defs><linearGradient id="fade" x1="0" x2="1"><stop offset="0" stop-color="{BG}" stop-opacity="1"/><stop offset=".45" stop-color="{BG}" stop-opacity=".92"/><stop offset="1" stop-color="{BG}" stop-opacity=".35"/></linearGradient></defs>
<rect width="{W}" height="{H}" fill="{BG}"/>
<g opacity=".55">{grid}</g>
<rect width="{W}" height="{H}" fill="url(#fade)"/>
<path d="{area}" fill="{ACCENT}" fill-opacity=".22"/>
<path d="{gpath}" fill="none" stroke="{TEXT2}" stroke-width="1.5" stroke-dasharray="5 5"/>
<path d="{tpath}" fill="none" stroke="{ACCENT}" stroke-width="3"/>
<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y0}" stroke="{TEXT2}" stroke-width="1"/>
<line x1="{X(k):.1f}" y1="{y1 - 10}" x2="{X(k):.1f}" y2="{y0 + 8}" stroke="#F2A600" stroke-width="2" stroke-dasharray="4 4"/>
<text x="{X(k) - 8:.1f}" y="{y1 - 16}" text-anchor="end" fill="#F2A600" font-family="{MONO}" font-size="15">K · price to beat</text>
<line x1="{X(0):.1f}" y1="{y0 - 6}" x2="{X(0):.1f}" y2="{y0 + 8}" stroke="{TEXT}" stroke-width="2"/>
<text x="{X(0):.1f}" y="{y0 + 28}" text-anchor="middle" fill="{TEXT}" font-family="{MONO}" font-size="15">S</text>
<text x="{X(1.6):.1f}" y="{Y(0.16):.1f}" fill="{ACCENT}" font-family="{MONO}" font-size="22" font-weight="600">p(Up) = {p_up:.2f}</text>
<text x="{x1}" y="{y0 + 28}" text-anchor="end" fill="{TEXT2}" font-family="{MONO}" font-size="13">— Student-t (ν≈4)   - - normal</text>
<text x="64" y="132" fill="{TEXT}" font-family="{MONO}" font-size="54" font-weight="700" letter-spacing="1">quant-vol-stack</text>
<rect x="64" y="156" width="96" height="4" fill="{ACCENT}"/>
<text x="64" y="204" fill="{TEXT}" font-family="{MONO}" font-size="20">HAR volatility × Student-t pricing</text>
<text x="64" y="234" fill="{TEXT2}" font-family="{MONO}" font-size="18">for Polymarket's 5- and 15-minute BTC Up/Down markets</text>
<text x="64" y="300" fill="{TEXT2}" font-family="{MONO}" font-size="15">research  ·  walk-forward backtest  ·  paper-trading simulator</text>
</svg>"""
    (OUT / "banner.svg").write_text(svg, encoding="utf-8")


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
        ax.spines[s].set_color("#30363D")
    ax.tick_params(colors=TEXT2, labelsize=9)


def charts():
    res = pickle.load(open(ROOT / "reports" / "backtest.pkl", "rb"))
    rows = res.rows
    tau = bt.by_tau(rows).loc[15]
    series = [("ewma_gauss", "EWMA vol + normal", TEXT2), ("ext_HAR_gauss", "HAR + normal", "#00B894"),
              ("tweet_HAR_t", "HAR(1,5,15) + Student-t", ACCENT), ("ext_HAR_t", "extended HAR + Student-t", "#F47230")]
    fig, ax = plt.subplots(figsize=(9, 4.2), facecolor=BG)
    for col, lab, c in series:
        imp = 100 * (1 - tau[col] / tau["naive_gauss"])
        ax.plot(tau.index, imp, color=c, lw=2.2, marker="o", ms=4, label=lab)
    ax.axhline(0, color="#30363D", lw=1)
    style(ax, "Out-of-sample log-loss improvement vs. constant-vol normal (15-min markets)",
          "minutes left to settlement", "improvement (%)")
    leg = ax.legend(frameon=False, fontsize=9, loc="upper right")
    for t in leg.get_texts():
        t.set_color(TEXT)
    fig.savefig(OUT / "logloss_by_tau.png", dpi=160, bbox_inches="tight", facecolor=BG)
    plt.close(fig)

    g = rows[rows.window == 15]
    fig, ax = plt.subplots(figsize=(4.8, 4.2), facecolor=BG)
    ax.plot([0, 1], [0, 1], color="#30363D", lw=1, ls="--")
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
    banner()
    charts()
    print("written:", sorted(p.name for p in OUT.iterdir()))
