"""Trading-terminal README assets: banner, KPI strip, results board and pipeline graph (SVG).

Same palette as volstack/dashboard.html. No data files needed: the figures below
come from reports/backtest_report.html (walk-forward, Apr 2025 -> Nov 2026).

    python scripts/make_terminal_assets.py
"""
import math
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"

BG, PANEL, GRID, BORDER = "#0b0f14", "#0e131a", "#18202a", "#222b36"
TEXT, MUTED, DIM = "#e6edf3", "#8b949e", "#3a4452"
GREEN, RED, AMBER, BLUE = "#3fb950", "#f85149", "#e3b341", "#58a6ff"
MONO = "ui-monospace,'SFMono-Regular','JetBrains Mono',Menlo,Consolas,'Liberation Mono',monospace"

# ---- backtest figures (reports/backtest_report.html) --------------------------
# market, decisions, [(model, is_student_t, log_loss, brier, delta_vs_constant_vol_pct)]
RESULTS = [
    ("15M", "813,414", [
        ("constant-vol normal", False, 0.4772, 0.1545, None),
        ("EWMA vol + normal", False, 0.4717, 0.1518, -1.15),
        ("extended HAR + normal", False, 0.4627, 0.1507, -3.04),
        ("HAR(1,5,15) + Student-t", True, 0.4489, 0.1496, -5.93),
        ("extended HAR + Student-t", True, 0.4480, 0.1494, -6.13),
    ]),
    ("5M", "697,220", [
        ("constant-vol normal", False, 0.4629, 0.1487, None),
        ("EWMA vol + normal", False, 0.4504, 0.1440, -2.70),
        ("extended HAR + normal", False, 0.4444, 0.1432, -4.01),
        ("HAR(1,5,15) + Student-t", True, 0.4312, 0.1426, -6.86),
        ("extended HAR + Student-t", True, 0.4304, 0.1424, -7.02),
    ]),
]
# minutes to close, nu (tails), c (scale), HAR R^2 -- extended HAR, last refit
HORIZON = [(1, 3.04, 1.698, 0.553), (3, 3.84, 1.627, 0.676), (5, 4.01, 1.605, 0.717),
           (10, 4.22, 1.569, 0.753), (14, 4.24, 1.554, 0.764)]
KPIS = [
    ("out-of-sample decisions", "1.51M", "walk-forward, monthly", MUTED),
    ("log loss · 15m markets", "0.4489", "−5.9% vs const vol", GREEN),
    ("log loss · 5m markets", "0.4312", "−6.9% vs const vol", GREEN),
    ("tail index ν", "3–4", "fat tails > extra lags", AMBER),
    ("gain, 1 min to close", "~10%", "vs ~2% at 14 min", MUTED),
]
TAPE = [
    [("15M ", MUTED), ("HAR(1,5,15)+t ", TEXT), ("LL 0.4489 ", TEXT), ("−5.9%", GREEN)],
    [("5M ", MUTED), ("HAR(1,5,15)+t ", TEXT), ("LL 0.4312 ", TEXT), ("−6.9%", GREEN)],
    [("15M ", MUTED), ("EXT HAR+t ", TEXT), ("LL 0.4480 ", TEXT), ("−6.1%", GREEN)],
    [("15M ", MUTED), ("EWMA+N ", TEXT), ("LL 0.4717 ", TEXT), ("−1.1%", GREEN)],
    [("TAILS ", MUTED), ("ν ≈ 3–4", AMBER)],
    [("FEE ", MUTED), ("0.07·p·(1−p)", TEXT)],
    [("SETTLE ", MUTED), ("60s TWAP", TEXT)],
    [("OOS ", MUTED), ("1.51M decisions", TEXT)],
    [("MODE ", MUTED), ("PAPER · no orders", AMBER)],
]


def f(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


def g(x):
    return str(int(round(x)))


def svg_open(w, h, label, extra_css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" aria-label="{label}">\n<style>text{{font-family:{MONO}}}{extra_css}</style>')


# ---- banner -------------------------------------------------------------------
W, H = 1280, 420
NU = 4                                         # Student-t tails in the drawing
PX0, PY0, PX1, PY1 = 640, 62, 1244, 398        # chart panel
CX0, CY0, CX1, CY1 = 656, 104, 1232, 352       # plot area
N, STEP, X_FIRST = 24, 12, 668                 # 1-min candles
X_NOW = X_FIRST + (N - 1) * STEP + 8
X_CLOSE = X_NOW + 100
TAU_LEFT, OPEN_IDX = 6, N - 9                  # 6 min to close, window opened 9 min ago
S_PX = 40.0                                    # Student-t scale at the close (px)
Y_S = 226.0
Y_K = Y_S + stats.t.ppf(0.64, NU) * S_PX       # K below S so that P(Up) = 0.64
P_UP = 1 - stats.t.cdf((Y_S - Y_K) / S_PX, NU)  # screen y grows downwards
ASK = 0.59
EDGE_C = (P_UP - ASK - 0.07 * ASK * (1 - ASK)) * 100
KTAG_W = 166


def _candles():
    """Random 1-min path that closes at S, opens the window at K and keeps clear of the K tag."""
    sig = S_PX / math.sqrt(TAU_LEFT) * 0.8     # per-minute move consistent with the cone
    k = np.arange(N)
    xc = X_FIRST + k * STEP
    for seed in range(5000):
        rng = np.random.default_rng(seed)
        rets = rng.standard_t(5, N) * sig * np.where(k < 10, 0.8, 1.0)
        yc = np.cumsum(-rets)
        yc = yc - yc[OPEN_IDX - 1] + Y_K
        yc = yc - np.clip((k - OPEN_IDX + 1) / (N - OPEN_IDX), 0, 1) * (yc[-1] - Y_S)
        yo = np.concatenate([[yc[0] + rets[0]], yc[:-1]])
        hi = np.minimum(yo, yc) - (np.abs(rng.normal(0, 5, N)) + 2)
        lo = np.maximum(yo, yc) + (np.abs(rng.normal(0, 5, N)) + 2)
        if hi.min() < CY0 + 10 or lo.max() > CY1 - 10 or np.ptp(yc) < 90:
            continue
        if np.any((xc - 4 < CX0 + KTAG_W) & (lo > Y_K - 16) & (hi < Y_K + 16)):
            continue
        return yo, yc, hi, lo
    raise RuntimeError("no candle path found")


def banner():
    yo, yc, hi, lo = _candles()
    parts = [p for item in TAPE for p in item + [("  ·  ", BORDER)]]
    tape_w = sum(len(t) for t, _ in parts) * 15 * 0.6
    spans = "".join(f'<tspan fill="{c}">{t}</tspan>' for t, c in parts)
    tape = f'<text id="tp" x="16" y="27" xml:space="preserve">{spans}</text>' + "".join(
        f'<use href="#tp" x="{f(i * tape_w)}"/>' for i in range(1, math.ceil(W / tape_w) + 1))
    css = (f"\n.tape{{animation:tape {tape_w / 38:.1f}s linear infinite}}"
           f"\n@keyframes tape{{from{{transform:translateX(0)}}to{{transform:translateX(-{f(tape_w)}px)}}}}"
           "\n.pulse{animation:pulse 1.6s ease-in-out infinite}"
           "\n@keyframes pulse{0%,100%{opacity:1}50%{opacity:.25}}"
           "\n@media (prefers-reduced-motion:reduce){.tape,.pulse{animation:none}}\n")
    o = [svg_open(W, H, "VOLSTACK: HAR volatility × Student-t pricing for Polymarket BTC Up/Down markets", css)]
    a = o.append
    a(f"""<defs>
<clipPath id="card"><rect width="{W}" height="{H}" rx="10"/></clipPath>
<clipPath id="plot"><rect x="{CX0}" y="{CY0}" width="{CX1 - CX0}" height="{CY1 - CY0}"/></clipPath>
<clipPath id="above"><rect x="{CX0}" y="{CY0}" width="{CX1 - CX0}" height="{f(Y_K - CY0)}"/></clipPath>
<clipPath id="below"><rect x="{CX0}" y="{f(Y_K)}" width="{CX1 - CX0}" height="{f(CY1 - Y_K)}"/></clipPath>
<pattern id="dots" width="16" height="16" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="{GRID}"/></pattern>
</defs>""")
    a('<g clip-path="url(#card)">')
    a(f'<rect width="{W}" height="{H}" fill="{BG}"/>')
    a(f'<rect width="600" height="{H}" fill="url(#dots)" opacity=".55"/>')
    a(f'<rect width="{W}" height="42" fill="{PANEL}"/><line x1="0" y1="42.5" x2="{W}" y2="42.5" stroke="{BORDER}"/>')
    a(f'<g font-size="15" class="tape">{tape}</g>')
    a("</g>")
    a(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="10" fill="none" stroke="{BORDER}"/>')

    # left block: wordmark + order ticket
    a(f'<text x="44" y="88" font-size="15" fill="{MUTED}">carloslopezparga / quant-vol-stack</text>')
    a(f'<text x="40" y="168" font-size="76" font-weight="700" letter-spacing="2">'
      f'<tspan fill="{TEXT}">VOL</tspan><tspan fill="{GREEN}">STACK</tspan></text>')
    a(f'<rect x="44" y="182" width="52" height="4" fill="{GREEN}"/>')
    a(f'<text x="44" y="226" font-size="24" font-weight="600" fill="{TEXT}">HAR volatility × Student-t pricing</text>')
    a(f'<text x="44" y="256" font-size="16" fill="{MUTED}">for Polymarket BTC Up/Down · 5- and 15-min windows</text>')
    ty, cw = 292, 112
    cells = [("model P(Up)", f"{P_UP:.3f}", TEXT), ("ask Up", f"{ASK:.3f}", TEXT),
             ("taker fee", f"{0.07 * ASK * (1 - ASK) * 100:.1f}¢", TEXT), ("edge", f"+{EDGE_C:.1f}¢", GREEN)]
    a(f'<rect x="44" y="{ty}" width="{cw * 4 + 112}" height="74" rx="4" fill="{PANEL}" stroke="{BORDER}"/>')
    for i, (lab, val, col) in enumerate(cells):
        x = 44 + i * cw
        if i:
            a(f'<line x1="{x + .5}" y1="{ty + 12}" x2="{x + .5}" y2="{ty + 62}" stroke="{BORDER}"/>')
        a(f'<text x="{x + 14}" y="{ty + 27}" font-size="14" fill="{MUTED}">{lab}</text>')
        a(f'<text x="{x + 14}" y="{ty + 57}" font-size="22" font-weight="600" fill="{col}">{val}</text>')
    ex = 44 + 4 * cw + 10
    a(f'<rect x="{ex}" y="{ty + 18}" width="92" height="38" rx="3" fill="#12261a" stroke="{GREEN}"/>')
    a(f'<text x="{ex + 46}" y="{ty + 43}" font-size="16" font-weight="700" fill="{GREEN}" text-anchor="middle">ENTER</text>')
    a(f'<text x="44" y="{ty + 100}" font-size="14" fill="{MUTED}">edge ≥ 3.0¢ threshold → fill against the book</text>')
    a(f'<rect x="452" y="{ty + 87}" width="148" height="20" rx="3" fill="none" stroke="{AMBER}"/>')
    a(f'<text x="526" y="{ty + 101}" font-size="12" fill="{AMBER}" text-anchor="middle">PAPER · FAKE MONEY</text>')

    # right panel: candles, HAR cone to the close, Student-t at expiry split at K
    a(f'<rect x="{PX0}" y="{PY0}" width="{PX1 - PX0}" height="{PY1 - PY0}" rx="6" fill="{PANEL}" stroke="{BORDER}"/>')
    a(f'<text x="{PX0 + 16}" y="{PY0 + 26}" font-size="14" fill="{TEXT}">BTC Up or Down · 15m</text>')
    fx = PX1 - 16
    for name, col in (("Polymarket", GREEN), ("Chainlink", AMBER), ("Binance", GREEN)):
        tw = len(name) * 14 * 0.6
        a(f'<text x="{f(fx)}" y="{PY0 + 26}" font-size="14" fill="{MUTED}" text-anchor="end">{name}</text>')
        a(f'<circle class="pulse" cx="{f(fx - tw - 9)}" cy="{PY0 + 21}" r="3.5" fill="{col}"/>')
        fx -= tw + 30
    a(f'<line x1="{PX0}" y1="{PY0 + 40.5}" x2="{PX1}" y2="{PY0 + 40.5}" stroke="{BORDER}"/>')
    grid = "".join(f"M{CX0} {gy + .5}H{CX1}" for gy in range(CY0 + 20, CY1, 40))
    a(f'<path d="{grid}" stroke="{GRID}"/>')
    x_open = X_FIRST + OPEN_IDX * STEP - 6
    a(f'<rect x="{x_open}" y="{CY0}" width="{X_CLOSE - x_open}" height="{CY1 - CY0}" fill="#ffffff" opacity=".018"/>')
    for xv, col, dash in ((x_open, DIM, ' stroke-dasharray="3 4"'), (X_NOW, MUTED, ""), (X_CLOSE, DIM, ' stroke-dasharray="3 4"')):
        a(f'<line x1="{xv + .5}" y1="{CY0}" x2="{xv + .5}" y2="{CY1}" stroke="{col}"{dash}/>')

    ts = np.linspace(0, 1, 21)
    xs = X_NOW + ts * (X_CLOSE - X_NOW)

    def band(q):
        hw = stats.t.ppf(q, NU) * S_PX * np.sqrt(ts)
        top = " ".join(f"{g(x)},{g(Y_S - h)}" for x, h in zip(xs, hw))
        bot = " ".join(f"{g(x)},{g(Y_S + h)}" for x, h in zip(xs[::-1], hw[::-1]))
        return top + " " + bot

    a(f'<defs><polygon id="c95" points="{band(0.95)}"/><polygon id="c75" points="{band(0.75)}"/></defs>')
    for clip, col in (("above", GREEN), ("below", RED)):
        a(f'<g clip-path="url(#{clip})" fill="{col}"><use href="#c95" opacity=".10"/><use href="#c75" opacity=".16"/></g>')
    hw = stats.t.ppf(0.95, NU) * S_PX * np.sqrt(ts)
    for sgn in (-1, 1):
        pts = " ".join(f"{g(x)},{g(Y_S + sgn * h)}" for x, h in zip(xs, hw))
        a(f'<polyline points="{pts}" fill="none" stroke="{MUTED}" stroke-width="1" stroke-dasharray="2 3" opacity=".7"/>')

    zs = np.linspace(-3.0, 3.0, 41)
    ys = Y_S + zs * S_PX
    pdf = stats.t.pdf(zs, NU)
    wmax = 70
    wx = X_CLOSE + pdf / pdf.max() * wmax
    poly = f"{X_CLOSE},{f(ys[0])} " + " ".join(f"{f(x)},{f(y)}" for x, y in zip(wx, ys)) + f" {X_CLOSE},{f(ys[-1])}"
    a('<g clip-path="url(#plot)">')
    a(f'<defs><polygon id="pdf" points="{poly}"/></defs>')
    for clip, col in (("above", GREEN), ("below", RED)):
        a(f'<g clip-path="url(#{clip})"><use href="#pdf" fill="{col}" fill-opacity=".28" stroke="{col}" stroke-width="1.6"/></g>')
    a("</g>")

    a(f'<line x1="{CX0}" y1="{f(Y_K)}" x2="{CX1}" y2="{f(Y_K)}" stroke="{AMBER}" stroke-width="1.2" stroke-dasharray="6 4"/>')
    a(f'<rect x="{CX0}" y="{f(Y_K - 11)}" width="{KTAG_W}" height="22" rx="3" fill="{AMBER}"/>')
    a(f'<text x="{CX0 + 10}" y="{f(Y_K + 5)}" font-size="14" font-weight="700" fill="{BG}">K · price to beat</text>')

    wick, body = {GREEN: [], RED: []}, {GREEN: [], RED: []}
    for i in range(N):
        cx = X_FIRST + i * STEP
        col = GREEN if yc[i] <= yo[i] else RED
        h = max(abs(yo[i] - yc[i]), 1.2)
        wick[col].append(f"M{cx + .5} {f(hi[i])}V{f(lo[i])}")
        body[col].append(f"M{cx - 3} {f(min(yo[i], yc[i]))}h7v{f(h)}h-7z")
    for col in (GREEN, RED):
        a(f'<path d="{"".join(wick[col])}" stroke="{col}"/><path d="{"".join(body[col])}" fill="{col}"/>')

    a(f'<circle cx="{X_NOW + .5}" cy="{f(Y_S)}" r="4.5" fill="{BG}" stroke="{TEXT}" stroke-width="2"/>')
    a(f'<text x="{X_NOW + 10}" y="{f(Y_S - 8)}" font-size="15" font-weight="700" fill="{TEXT}">S</text>')
    lx = X_CLOSE + wmax + 12
    a(f'<text x="{lx}" y="{f(Y_S - 52)}" font-size="13" fill="{MUTED}">P(Up)</text>')
    a(f'<text x="{lx}" y="{f(Y_S - 32)}" font-size="20" font-weight="700" fill="{GREEN}">{P_UP:.2f}</text>')
    a(f'<text x="{lx}" y="{f(Y_K + 50)}" font-size="13" fill="{MUTED}">P(Down)</text>')
    a(f'<text x="{lx}" y="{f(Y_K + 70)}" font-size="20" font-weight="700" fill="{RED}">{1 - P_UP:.2f}</text>')
    a(f'<text x="{X_NOW + 8}" y="{CY0 + 16}" font-size="13" fill="{MUTED}">HAR σ(τ)</text>')
    ay = CY1 + 22
    a(f'<text x="{x_open}" y="{ay}" font-size="13" fill="{MUTED}" text-anchor="middle">open</text>')
    a(f'<text x="{X_NOW}" y="{ay}" font-size="13" fill="{TEXT}" text-anchor="middle">now</text>')
    a(f'<text x="{X_CLOSE}" y="{ay}" font-size="13" fill="{MUTED}" text-anchor="middle">close · 60s TWAP</text>')
    a(f'<text x="{CX0}" y="{ay}" font-size="13" fill="{MUTED}">1m bars</text>')
    a(f'<text x="{PX1 - 12}" y="{ay + 20}" font-size="11" fill="{MUTED}" text-anchor="end" opacity=".9">schematic · not live data</text>')
    a("</svg>")
    return "\n".join(o)


# ---- KPI strip ----------------------------------------------------------------
def kpis():
    kw, kh, gap = 1280, 132, 14
    tw = (kw - gap * (len(KPIS) - 1)) / len(KPIS)
    o = [svg_open(kw, kh, "Backtest summary: 1.51M out-of-sample decisions; log loss 0.4489 (15m, −5.9%) and "
                          "0.4312 (5m, −6.9%) vs constant vol; tail index 3–4; ~10% gain one minute before close")]
    for i, (lab, val, sub, col) in enumerate(KPIS):
        x = i * (tw + gap)
        accent = DIM if col == MUTED else col
        o.append(f'<rect x="{f(x + .5)}" y=".5" width="{f(tw - 1)}" height="{kh - 1}" rx="6" fill="{PANEL}" stroke="{BORDER}"/>')
        o.append(f'<rect x="{f(x + 18)}" y="18" width="18" height="3" fill="{accent}"/>')
        o.append(f'<text x="{f(x + 18)}" y="44" font-size="15" fill="{MUTED}">{lab}</text>')
        o.append(f'<text x="{f(x + 18)}" y="88" font-size="38" font-weight="600" fill="{TEXT}">{val}</text>')
        o.append(f'<text x="{f(x + 18)}" y="114" font-size="15" fill="{col}">{sub}</text>')
    o.append("</svg>")
    return "\n".join(o)


# ---- results board ------------------------------------------------------------
def results():
    rw, rh = 1280, 480
    lw = 800                    # left panel width
    rx0 = lw + 16               # right panel x
    o = [svg_open(rw, rh, "Results: log loss and Brier for five models on 15- and 5-minute markets; "
                          "Student-t models lead (−5.9% to −7.0% vs constant vol). Tail index, scale and HAR R² "
                          "by minutes to close. Taker fee curve 0.07·p·(1−p), 1.75¢ at 50¢.")]
    a = o.append

    # left: leaderboard
    a(f'<rect x=".5" y=".5" width="{lw - 1}" height="{rh - 1}" rx="6" fill="{PANEL}" stroke="{BORDER}"/>')
    a(f'<text x="20" y="29" font-size="15" fill="{TEXT}">Log loss · out of sample, lower is better</text>')
    a(f'<rect x="{lw - 214}" y="19" width="10" height="10" fill="{GREEN}"/>'
      f'<text x="{lw - 198}" y="29" font-size="13" fill="{MUTED}">Student-t</text>')
    a(f'<rect x="{lw - 104}" y="19" width="10" height="10" fill="{BLUE}"/>'
      f'<text x="{lw - 88}" y="29" font-size="13" fill="{MUTED}">normal</text>')
    a(f'<line x1="0" y1="44.5" x2="{lw}" y2="44.5" stroke="{BORDER}"/>')
    bx, bw, dmax = 300, 234, 7.5
    a(f'<text x="20" y="70" font-size="13" fill="{MUTED}">model</text>')
    a(f'<text x="{bx}" y="70" font-size="13" fill="{MUTED}">Δ vs constant-vol normal</text>')
    a(f'<text x="680" y="70" font-size="13" fill="{MUTED}" text-anchor="end">log loss</text>')
    a(f'<text x="780" y="70" font-size="13" fill="{MUTED}" text-anchor="end">brier</text>')
    y = 84
    for market, n_dec, rows in RESULTS:
        a(f'<rect x="20" y="{y + 6}" width="40" height="20" rx="3" fill="{GRID}" stroke="{DIM}"/>')
        a(f'<text x="40" y="{y + 21}" font-size="13" font-weight="700" fill="{TEXT}" text-anchor="middle">{market}</text>')
        a(f'<text x="72" y="{y + 21}" font-size="13" fill="{MUTED}">{n_dec} decisions</text>')
        y += 34
        best = min(r[2] for r in rows)
        for name, is_t, ll, brier, delta in sorted(rows, key=lambda r: r[2]):
            if ll == best:
                a(f'<rect x="8" y="{y}" width="{lw - 16}" height="30" rx="3" fill="{GREEN}" fill-opacity=".07"/>')
            col = GREEN if is_t else BLUE
            weight = ' font-weight="600"' if ll == best else ""
            fill = TEXT if delta is not None else MUTED
            a(f'<text x="20" y="{y + 20}" font-size="15" fill="{fill}"{weight}>{name}</text>')
            if delta is None:
                a(f'<line x1="{bx + .5}" y1="{y + 8}" x2="{bx + .5}" y2="{y + 22}" stroke="{DIM}"/>')
                a(f'<text x="600" y="{y + 20}" font-size="15" fill="{MUTED}" text-anchor="end">base</text>')
            else:
                op = "" if is_t else ' fill-opacity=".75"'
                a(f'<rect x="{bx}" y="{y + 9}" width="{f(abs(delta) / dmax * bw)}" height="12" rx="1" fill="{col}"{op}/>')
                dtxt = f"{delta:+.2f}%".replace("-", "−")
                a(f'<text x="600" y="{y + 20}" font-size="15" fill="{col}" text-anchor="end">{dtxt}</text>')
            a(f'<text x="680" y="{y + 20}" font-size="15" fill="{TEXT}" text-anchor="end">{ll:.4f}</text>')
            a(f'<text x="780" y="{y + 20}" font-size="15" fill="{MUTED}" text-anchor="end">{brier:.4f}</text>')
            y += 30
        y += 12

    # right: fitted per horizon + fee curve
    rwid = rw - rx0
    x0 = rx0 + 20
    xr = rw - 20
    a(f'<rect x="{rx0 + .5}" y=".5" width="{rwid - 1}" height="{rh - 1}" rx="6" fill="{PANEL}" stroke="{BORDER}"/>')
    a(f'<text x="{x0}" y="29" font-size="15" fill="{TEXT}">Fitted per horizon</text>')
    a(f'<text x="{xr}" y="29" font-size="13" fill="{MUTED}" text-anchor="end">extended HAR · last refit</text>')
    a(f'<line x1="{rx0}" y1="44.5" x2="{rw}" y2="44.5" stroke="{BORDER}"/>')
    nx, nb = x0 + 54, 96          # nu bar
    cxr = x0 + 236                # c value (right aligned)
    r2x, r2b = x0 + 252, 92       # R^2 bar
    a(f'<text x="{x0}" y="70" font-size="13" fill="{MUTED}">τ</text>')
    a(f'<text x="{nx}" y="70" font-size="13" fill="{MUTED}">ν tails</text>')
    a(f'<text x="{cxr}" y="70" font-size="13" fill="{MUTED}" text-anchor="end">c</text>')
    a(f'<text x="{r2x}" y="70" font-size="13" fill="{MUTED}">R² HAR</text>')
    y = 84
    for tau, nu, c, r2 in HORIZON:
        a(f'<text x="{x0}" y="{y + 21}" font-size="15" fill="{TEXT}">{tau}m</text>')
        a(f'<rect x="{nx}" y="{y + 10}" width="{f(nu / 4.5 * nb * .62)}" height="12" rx="1" fill="{AMBER}"/>')
        a(f'<text x="{nx + nb + 8}" y="{y + 21}" font-size="15" fill="{AMBER}" text-anchor="end">{nu:.2f}</text>')
        a(f'<text x="{cxr}" y="{y + 21}" font-size="15" fill="{TEXT}" text-anchor="end">{c:.3f}</text>')
        a(f'<rect x="{r2x}" y="{y + 10}" width="{f(r2 * r2b * .58)}" height="12" rx="1" fill="{BLUE}" fill-opacity=".85"/>')
        a(f'<text x="{xr}" y="{y + 21}" font-size="15" fill="{BLUE}" text-anchor="end">{r2:.3f}</text>')
        y += 32
    a(f'<text x="{x0}" y="{y + 16}" font-size="13" fill="{MUTED}">fatter tails (lower ν) near the close</text>')
    y += 34
    a(f'<line x1="{rx0}" y1="{y + .5}" x2="{rw}" y2="{y + .5}" stroke="{BORDER}"/>')

    # fee curve
    a(f'<text x="{x0}" y="{y + 28}" font-size="15" fill="{TEXT}">Taker fee per share</text>')
    a(f'<text x="{xr}" y="{y + 28}" font-size="13" fill="{MUTED}" text-anchor="end">0.07 · p · (1 − p)</text>')
    px0, px1 = x0 + 8, xr - 8
    py0, py1 = rh - 40, y + 56          # baseline, top (2¢)
    ps = np.linspace(0, 1, 41)
    fee = 0.07 * ps * (1 - ps) * 100
    X = lambda p: px0 + p * (px1 - px0)  # noqa: E731
    Y = lambda c: py0 - c / 2.0 * (py0 - py1)  # noqa: E731
    pts = " ".join(f"{f(X(p))},{f(Y(c))}" for p, c in zip(ps, fee))
    a(f'<path d="M{f(X(0))} {f(py0)}L{pts.replace(" ", "L")}L{f(X(1))} {f(py0)}Z" fill="{RED}" fill-opacity=".12"/>')
    a(f'<polyline points="{pts}" fill="none" stroke="{RED}" stroke-width="2"/>')
    a(f'<line x1="{px0}" y1="{py0 + .5}" x2="{px1}" y2="{py0 + .5}" stroke="{DIM}"/>')
    a(f'<line x1="{f(X(.5))}" y1="{f(Y(1.75))}" x2="{f(X(.5))}" y2="{py0}" stroke="{DIM}" stroke-dasharray="3 4"/>')
    a(f'<circle cx="{f(X(.5))}" cy="{f(Y(1.75))}" r="4" fill="{BG}" stroke="{RED}" stroke-width="2"/>')
    a(f'<text x="{f(X(.5) + 12)}" y="{f(Y(1.75) - 6)}" font-size="15" font-weight="600" fill="{TEXT}">1.75¢ at 50¢</text>')
    for p, lab in ((0, "0¢"), (.5, "50¢"), (1, "$1")):
        anchor = "start" if p == 0 else "end" if p == 1 else "middle"
        a(f'<text x="{f(X(p))}" y="{py0 + 20}" font-size="13" fill="{MUTED}" text-anchor="{anchor}">{lab}</text>')
    a("</svg>")
    return "\n".join(o)


# ---- pipeline graph -----------------------------------------------------------
def _edge(x1, y1, x2, y2, col, dur, delay=0.0, bend=0.5):
    dx = (x2 - x1) * bend
    d = f"M{f(x1)} {f(y1)}C{f(x1 + dx)} {f(y1)} {f(x2 - dx)} {f(y2)} {f(x2)} {f(y2)}"
    return (f'<path d="{d}" fill="none" stroke="{col}" stroke-opacity=".28" stroke-width="1.5"/>'
            f'<path class="flow" d="{d}" fill="none" stroke="{col}" stroke-width="2" stroke-dasharray="3 13" '
            f'style="animation-duration:{dur:.1f}s;animation-delay:-{delay:.1f}s"/>')


def _box(cx, cy, w, h, title, sub, col, fill=PANEL):
    x, y = cx - w / 2, cy - h / 2
    return (f'<rect x="{f(x)}" y="{f(y)}" width="{w}" height="{h}" rx="5" fill="{fill}" stroke="{col}" stroke-width="1.5"/>'
            f'<text x="{f(cx)}" y="{f(cy - 3)}" font-size="15" font-weight="600" fill="{TEXT}" text-anchor="middle">{title}</text>'
            f'<text x="{f(cx)}" y="{f(cy + 16)}" font-size="12" fill="{MUTED}" text-anchor="middle">{sub}</text>')


def architecture():
    aw, ah = 1280, 470
    css = ("\n.flow{animation:flow 1.6s linear infinite}"
           "\n@keyframes flow{to{stroke-dashoffset:-32}}"
           "\n.node{animation:node 2.4s ease-in-out infinite}"
           "\n@keyframes node{0%,100%{opacity:.35}50%{opacity:1}}"
           "\n@media (prefers-reduced-motion:reduce){.flow,.node{animation:none}}\n")
    o = [svg_open(aw, ah, "Pipeline: BTC bars to realized-variance features, one HAR fit per horizon, variance to "
                          "close, Student-t probability of Up, then value and pair-lock rules against the order "
                          "book, fractional Kelly sizing and a paper fill settled on the 60-second TWAP.", css)]
    a = o.append
    a(f'<rect x=".5" y=".5" width="{aw - 1}" height="{ah - 1}" rx="8" fill="{BG}" stroke="{BORDER}"/>')
    a(f'<pattern id="gd" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="{GRID}"/></pattern>')
    a(f'<rect x="1" y="46" width="{aw - 2}" height="{ah - 47}" fill="url(#gd)" opacity=".7"/>')
    a(f'<text x="24" y="29" font-size="15" fill="{TEXT}">Pipeline · runs every second</text>')
    a(f'<text x="{aw - 24}" y="29" font-size="13" fill="{MUTED}" text-anchor="end">read-only market data → paper fills · no keys, no orders</text>')
    a(f'<line x1="0" y1="44.5" x2="{aw}" y2="44.5" stroke="{BORDER}"/>')

    # nodes
    ins = [(130, 140, "BTC 1-min bars", "Binance · Chainlink"), (130, 255, "S · K · time left", "window state"),
           (130, 380, "Order book", "Polymarket Up / Down")]
    rv = [(335, 105, "RV1"), (335, 165, "RV5"), (335, 225, "RV15")]
    har_x, har_y0, har_dy = 478, 92, 15.5
    har = [(har_x, har_y0 + i * har_dy) for i in range(14)]
    sig = (628, 195)
    tdist = (790, 195)
    pup = (948, 195)
    rules = [(1132, 125, "Value rule", "P − ask − fee ≥ thr"), (1132, 215, "Pair lock", "cost ≤ 1 − margin")]
    kelly = (1132, 305, "Kelly sizing", "trade · market caps")
    fill = (1132, 395, "Paper fill", "settles on 60s TWAP")

    # edges (drawn first)
    for i, (x, y, _) in enumerate(rv):
        a(_edge(220, 140, x - 24, y, BLUE, 1.6, i * .3))
        for j, (hx, hy) in enumerate(har):
            if (i + j) % 2 == 0 or j in (0, 13):
                a(f'<path d="M{x + 24} {y}C{x + 70} {y} {hx - 50} {f(hy)} {hx - 8} {f(hy)}" fill="none" stroke="{GREEN}" stroke-opacity=".13"/>')
    for hx, hy in har:
        a(f'<path d="M{hx + 8} {f(hy)}C{hx + 60} {f(hy)} {sig[0] - 120} {sig[1]} {sig[0] - 66} {sig[1]}" fill="none" stroke="{GREEN}" stroke-opacity=".16"/>')
    a(_edge(sig[0] + 66, sig[1], tdist[0] - 66, tdist[1], GREEN, 1.2))
    a(_edge(tdist[0] + 66, tdist[1], pup[0] - 38, pup[1], GREEN, 1.2, .4))
    ctx = "M220 255C360 330 720 330 790 222"            # S, K, tau -> Student-t (from below)
    a(f'<path d="{ctx}" fill="none" stroke="{BLUE}" stroke-opacity=".28" stroke-width="1.5"/>'
      f'<path class="flow" d="{ctx}" fill="none" stroke="{BLUE}" stroke-width="2" stroke-dasharray="3 13" style="animation-duration:2.2s"/>')
    for _, ry, _, _ in rules:
        a(_edge(pup[0] + 38, pup[1], 1022, ry, AMBER, 1.4, ry / 100))
    # order book bus: along the bottom, up the column left of the rules
    bus = ("M220 380C520 380 640 420 900 420H996Q1004 420 1004 412V145Q1004 137 1012 137H1022"
           "M1004 227H1022M1004 407H1022")
    a(f'<path d="{bus}" fill="none" stroke="{BLUE}" stroke-opacity=".28" stroke-width="1.5"/>'
      f'<path class="flow" d="{bus}" fill="none" stroke="{BLUE}" stroke-width="2" stroke-dasharray="3 13" style="animation-duration:2.6s"/>')
    # rules -> Kelly (right bracket), Kelly -> fill
    brk = "M1242 125H1252Q1258 125 1258 131V299Q1258 305 1252 305H1242M1242 215H1258"
    a(f'<path d="{brk}" fill="none" stroke="{AMBER}" stroke-opacity=".28" stroke-width="1.5"/>'
      f'<path class="flow" d="{brk}" fill="none" stroke="{AMBER}" stroke-width="2" stroke-dasharray="3 13"/>')
    a(f'<path d="M1132 331V369" stroke="{GREEN}" stroke-opacity=".3" stroke-width="1.5"/>'
      f'<path class="flow" d="M1132 331V369" stroke="{GREEN}" stroke-width="2" stroke-dasharray="3 13"/>')

    # draw nodes
    for x, y, t, s in ins:
        a(_box(x, y, 180, 50, t, s, BLUE))
    for x, y, t in rv:
        a(f'<circle cx="{x}" cy="{y}" r="24" fill="{PANEL}" stroke="{BLUE}" stroke-width="1.5"/>'
          f'<text x="{x}" y="{y + 5}" font-size="13" font-weight="600" fill="{TEXT}" text-anchor="middle">{t}</text>')
    a(f'<text x="335" y="72" font-size="12" fill="{MUTED}" text-anchor="middle">Garman–Klass RV</text>')
    for i, (hx, hy) in enumerate(har):
        a(f'<circle cx="{hx}" cy="{f(hy)}" r="6" fill="{BG}" stroke="{GREEN}" stroke-width="1.5"/>'
          f'<circle class="node" cx="{hx}" cy="{f(hy)}" r="3" fill="{GREEN}" style="animation-delay:-{i * .17:.2f}s"/>')
    a(f'<text x="{har_x - 14}" y="{har_y0 + 4}" font-size="11" fill="{MUTED}" text-anchor="end">τ=1</text>')
    a(f'<text x="{har_x - 14}" y="{f(har[-1][1] + 4)}" font-size="11" fill="{MUTED}" text-anchor="end">τ=14</text>')
    a(f'<text x="{har_x + 30}" y="72" font-size="12" fill="{MUTED}" text-anchor="middle">HAR · one fit per horizon</text>')
    a(_box(sig[0], sig[1], 132, 52, "σ²(τ) to close", "Duan smearing", GREEN))
    a(_box(tdist[0], tdist[1], 132, 52, "Student-t", "ν, c per horizon", GREEN))
    a(f'<circle cx="{pup[0]}" cy="{pup[1]}" r="46" fill="{GREEN}" fill-opacity=".06" class="node"/>'
      f'<circle cx="{pup[0]}" cy="{pup[1]}" r="38" fill="#12261a" stroke="{GREEN}" stroke-width="2"/>'
      f'<text x="{pup[0]}" y="{pup[1] + 6}" font-size="17" font-weight="700" fill="{GREEN}" text-anchor="middle">P(Up)</text>')
    for x, y, t, s in rules:
        a(_box(x, y, 220, 52, t, s, AMBER, "#1a170c"))
    a(_box(kelly[0], kelly[1], 220, 52, kelly[2], kelly[3], AMBER, "#1a170c"))
    a(_box(fill[0], fill[1], 220, 52, fill[2], fill[3], GREEN, "#12261a"))
    a(f'<rect x="{1132 - 64}" y="{fill[1] + 34}" width="128" height="18" rx="3" fill="none" stroke="{AMBER}"/>'
      f'<text x="1132" y="{fill[1] + 47}" font-size="11" fill="{AMBER}" text-anchor="middle">PAPER · FAKE MONEY</text>')
    # fee tag on the book edge
    a(f'<rect x="700" y="409" width="196" height="22" rx="3" fill="{BG}" stroke="{DIM}"/>'
      f'<text x="798" y="424" font-size="12" fill="{MUTED}" text-anchor="middle">taker fee 0.07·p·(1−p)</text>')
    # legend
    lx, ly = 24, ah - 18
    for col, lab in ((BLUE, "market data"), (GREEN, "model"), (AMBER, "decision")):
        a(f'<circle cx="{lx + 5}" cy="{ly - 4}" r="4" fill="{col}"/><text x="{lx + 14}" y="{ly}" font-size="12" fill="{MUTED}">{lab}</text>')
        lx += 14 + len(lab) * 7.2 + 22
    a("</svg>")
    return "\n".join(o)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in (("banner.svg", banner), ("kpis.svg", kpis), ("results.svg", results),
                     ("architecture.svg", architecture)):
        (OUT / name).write_text(fn() + "\n", encoding="utf-8")
    print("written: banner.svg kpis.svg results.svg architecture.svg")


if __name__ == "__main__":
    main()
