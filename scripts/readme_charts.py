"""The charts of the README, in its two languages, and of reports/backtest.md: SVG, one layout for a computer and one
for a phone, in GitHub's two themes.

    python scripts/readme_charts.py            # redraws docs/assets/*.svg from docs/assets/readme_charts.json
    python scripts/readme_charts.py --data     # first refreshes the backtest numbers from reports/backtest.pkl

The JSON holds every number that is drawn, so the charts can be redrawn, or checked, without running the
quarter-of-an-hour backtest. The hold-out numbers are the table at the top of reports/holdout.md.
Drawing uses the standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
DATA = OUT / "readme_charts.json"

THEMES = {
    "dark": {"page": "#0d1117", "text": "#f0f6fc", "soft": "#9198a1", "grid": "#262c36", "axis": "#656c76",
             "a": "#22a5b5", "b": "#e8622a", "c": "#7d8df5", "grey": "#9198a1"},
    "light": {"page": "#ffffff", "text": "#1f2328", "soft": "#59636e", "grid": "#e4e8ec", "axis": "#8c959f",
              "a": "#1598a8", "b": "#e8551a", "c": "#3d5bd9", "grey": "#7d8590"},
}
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"

# column of the backtest, name in the legend, colour
BY_MINUTE = [("ext_HAR_t", "extended HAR + Student-t", "a"), ("tweet_HAR_t", "HAR(1,5,15) + Student-t", "b"),
             ("ext_HAR_gauss", "extended HAR + normal", "c"), ("ewma_gauss", "EWMA vol + normal", "grey")]
CALIBRATION = [("tweet_HAR_t", "HAR(1,5,15) + Student-t", "b"), ("naive_gauss", "naive (30-day vol, normal)", "grey")]

# What the charts of README.es.md say.
ES = {
    "extended HAR + Student-t": "HAR ampliado + t de Student",
    "HAR(1,5,15) + Student-t": "HAR(1,5,15) + t de Student",
    "extended HAR + normal": "HAR ampliado + normal",
    "EWMA vol + normal": "volatilidad EWMA + normal",
    "naive (30-day vol, normal)": "ingenuo (volatilidad de 30 días, normal)",
    "Better near the close, thanks to the fat tails": "Mejor cerca del cierre, por las colas gordas",
    "Log loss cut against the naive model, 15-minute markets": "Pérdida logarítmica que le quita al ingenuo, a 15 min",
    "minutes left": "minutos que quedan",
    "When it says 60 %, it happens 60 %": "Cuando dice un 60 %, pasa un 60 %",
    "Observed minus predicted, in points: 0 is perfect": "Lo que pasa menos lo que dice, en puntos: ideal, 0",
    "what the model says for Up": "lo que el modelo dice de Up",
    "The gain of the study did not come back": "La ganancia del estudio no se repitió",
    "Return per dollar of each entry rule, simulated": "Lo que da por dólar cada regla de entrada, simulado",
    "edge study, November": "estudio, noviembre",
    "7 new days, December, with 90 % interval": "7 días nuevos, diciembre, con intervalo del 90 %",
    "break-even": "ni gana ni pierde",
    "A · uncorrected, any price": "A · sin corregir, a cualquier precio",
    "C · corrected, edge ≥ 0.05": "C · corregido, ventaja ≥ 0,05",
    "D · corrected, edge ≥ 0.08": "D · corregido, ventaja ≥ 0,08",
    "E · rule C, last 6 minutes": "E · regla C, últimos 6 minutos",
    "P · the simulator's defaults": "P · la que trae el simulador",
}


def spanish(text: str) -> str:
    """A text without a translation stops the drawing: nothing stays in English by accident."""
    return ES[text] if re.search("[A-Za-z]{2}", text) else re.sub(r"(?<=\d)\.(?=\d)", ",", text)


def refresh() -> None:
    """Take the numbers of the backtest charts out of reports/backtest.pkl."""
    import pickle

    sys.path.insert(0, str(ROOT))
    from volstack import backtest as bt

    with open(ROOT / "reports" / "backtest.pkl", "rb") as f:
        result = pickle.load(f)
    rows = result.rows
    tau = bt.by_tau(rows).loc[15]
    data = json.loads(DATA.read_text(encoding="utf-8"))
    data["by_minute"] = {c: [[int(t), round(100 * (1 - v / n), 3)] for t, v, n in zip(tau.index, tau[c], tau["naive_gauss"], strict=True)]
                         for c, *_ in BY_MINUTE}
    g = rows[rows.window == 15]
    data["calibration"] = {}
    for c, *_ in CALIBRATION:
        r = bt.reliability(g, c, bins=20)
        data["calibration"][c] = [[round(p, 4), round(y, 4)] for p, y, n in zip(r.p_mean, r.y_mean, r.n, strict=True) if n > 200]
    data["by_month"] = []
    for (month, window), g in rows.groupby([rows.time.dt.strftime("%Y-%m"), "window"]):
        ours, naive, ewma = (bt.logloss(g.y, g[c]) for c in ("ext_HAR_t", "naive_gauss", "ewma_gauss"))
        data["by_month"].append({"month": month, "window": int(window), "decisions": len(g),
                                 "vs_naive": round(100 * (1 - ours / naive), 2), "vs_ewma": round(100 * (1 - ours / ewma), 2)})
    last = max(result.fits)
    data["span"] = [f"{rows.time.min():%Y-%m-%d}", f"{rows.time.max():%Y-%m-%d}"]
    data["summary"] = [{"window": int(r["window"][:-1]), "model": r["model"], "decisions": int(r["n"]), "logloss": round(r["logloss"], 4),
                        "brier": round(r["brier"], 4), "vs_naive": round(r["logloss_vs_naive_%"], 2)} for _, r in bt.summary(rows).iterrows()]
    fit = result.fits[last]["ext_HAR_t"]
    data["last_fit"] = {"month": last[:7], "rows": [[int(t), round(fit["tcal"]["nu"][t], 2), round(fit["tcal"]["c"][t], 3), round(fit["har"]["r2"][t], 3)]
                                                    for t in ("1", "3", "5", "10", "14")]}
    data["tails"] = {tau: [[month[:7], round(fits["ext_HAR_t"]["tcal"]["nu"][tau], 3)] for month, fits in sorted(result.fits.items())]
                     for tau in ("1", "5", "14")}
    DATA.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


class Svg:
    def __init__(self, w: float, h: float, theme: dict, lang: str = "en"):
        self.w, self.h, self.t, self.p, self.lang = w, h, theme, [], lang

    def text(self, x, y, s, size=13, fill="soft", anchor="start", weight=400, halo=False):
        """`halo` clears the grid behind the letters."""
        s = spanish(s) if self.lang == "es" else s
        back = f' paint-order="stroke" stroke="{self.t["page"]}" stroke-width="6" stroke-linejoin="round"' if halo else ""
        self.p.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{self.t[fill]}" text-anchor="{anchor}" '
                      f'font-weight="{weight}"{back}>{escape(s)}</text>')

    def line(self, x1, y1, x2, y2, stroke="grid", w=1.0, dash="", cap="butt"):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.p.append(f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" stroke="{self.t[stroke]}" stroke-width="{w}" stroke-linecap="{cap}"{d}/>')

    def curve(self, pts, stroke, w=2.0, dash=""):
        d = "L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        more = f' stroke-dasharray="{dash}"' if dash else ""
        self.p.append(f'<path d="M{d}" stroke="{self.t[stroke]}" stroke-width="{w}" fill="none" stroke-linejoin="round" '
                      f'stroke-linecap="round"{more}/>')

    def dot(self, x, y, fill, r=4.5, hollow=False, ring=True):
        if not ring:
            self.p.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{self.t[fill]}"/>')
        elif hollow:
            self.p.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r - .5}" fill="{self.t["page"]}" stroke="{self.t[fill]}" stroke-width="2"/>')
        else:
            self.p.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{self.t[fill]}" stroke="{self.t["page"]}" stroke-width="2"/>')

    def out(self) -> str:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w:g} {self.h:g}" width="{self.w:g}" height="{self.h:g}" '
                f'font-family="{FONT}">\n' + "\n".join(self.p) + "\n</svg>\n")


def signed(v: float, digits: int = 1) -> str:
    return f"{v:+.{digits}f}".replace("-", "−") + " %"


def legend(s: Svg, x: float, y: float, items, step: float = 20) -> None:
    for i, (name, colour) in enumerate(items):
        s.line(x, y + i * step - 4, x + 18, y + i * step - 4, colour, 3, cap="round")
        s.text(x + 26, y + i * step, name, 13, "text")


def by_minute(s: Svg, d: dict, x: float, y: float, w: float, h: float) -> None:
    s.text(x, y, "Better near the close, thanks to the fat tails", 15, "text", weight=600)
    s.text(x, y + 20, "Log loss cut against the naive model, 15-minute markets", 12.5)
    legend(s, x, y + 46, [(n, c) for _, n, c in BY_MINUTE])
    left, right, top, bottom = x + 34, x + w - 50, y + 134, y + h - 38
    fx, fy = lambda t: right - (t - 1) / 13 * (right - left), lambda v: bottom - v / 12 * (bottom - top)
    for v in (0, 4, 8, 12):
        s.line(left, fy(v), right, fy(v), "axis" if v == 0 else "grid")
        s.text(left - 8, fy(v) + 4, f"{v} %" if v else "0", 12, anchor="end")
    for t in (14, 10, 5, 1):
        s.text(fx(t), bottom + 18, str(t), 12, anchor="middle")
    s.text((left + right) / 2, bottom + 35, "minutes left", 12, anchor="middle")
    for c, _, colour in reversed(BY_MINUTE):
        pts = [(fx(t), fy(v)) for t, v in d[c]]
        s.curve(pts, colour)
        s.dot(*pts[0], colour)
    for c in ("ext_HAR_t", "ewma_gauss", "ext_HAR_gauss"):
        s.text(right + 9, fy(d[c][0][1]) + 4, f"{d[c][0][1]:.1f} %", 12.5, "text", weight=600)


def calibration(s: Svg, d: dict, x: float, y: float, w: float, h: float) -> None:
    s.text(x, y, "When it says 60 %, it happens 60 %", 15, "text", weight=600)
    s.text(x, y + 20, "Observed minus predicted, in points: 0 is perfect", 12.5)
    legend(s, x, y + 46, [(n, c) for _, n, c in CALIBRATION])
    left, right, top, bottom = x + 34, x + w - 8, y + 94, y + h - 38
    fx, fy = lambda p: left + p * (right - left), lambda e: (top + bottom) / 2 - e / 6 * (bottom - top) / 2
    for v in (6, 3, 0, -3, -6):
        s.line(left, fy(v), right, fy(v), "axis" if v == 0 else "grid")
        s.text(left - 8, fy(v) + 4, f"{v:+d}".replace("-", "−") if v else "0", 12, anchor="end")
    for p in (0, .25, .5, .75, 1):
        s.text(fx(p), bottom + 18, f"{100 * p:.0f} %", 12, anchor="middle" if p < 1 else "end")
    s.text((left + right) / 2, bottom + 35, "what the model says for Up", 12, anchor="middle")
    for c, _, colour in reversed(CALIBRATION):
        pts = [(fx(p), fy(100 * (o - p))) for p, o in d[c]]
        s.curve(pts, colour)
        for q in pts:
            s.dot(*q, colour, 3, ring=False)


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def months_axis(s: Svg, months: list[str], fx, y: float) -> None:
    """April with its year, October without: four labels that fit next to each other on a phone."""
    for i, m in enumerate(months):
        if m[5:] in ("04", "10"):
            s.text(fx(i), y, MONTHS[int(m[5:]) - 1] + (f" {m[:4]}" if m[5:] == "04" else ""), 12, anchor="start" if i == 0 else "middle")


def by_month(s: Svg, d: dict, x: float, y: float, w: float, h: float) -> None:
    months = sorted({r["month"] for r in d})
    s.text(x, y, f"Better in each of the {len(months)} months", 15, "text", weight=600)
    s.text(x, y + 20, "Log loss cut against the naive model, best model", 12.5)
    for i, (name, dash) in enumerate((("15-minute markets", ""), ("5-minute markets", "1 6"))):
        kx = x + i * 160
        s.curve([(kx, y + 42), (kx + 18, y + 42)], "a", 3, dash)
        s.text(kx + 26, y + 46, name, 13, "text")
    left, right, top, bottom = x + 34, x + w - 8, y + 74, y + h - 24
    fx, fy = lambda i: left + i / (len(months) - 1) * (right - left), lambda v: bottom - v / 12 * (bottom - top)
    for v in (0, 4, 8, 12):
        s.line(left, fy(v), right, fy(v), "axis" if v == 0 else "grid")
        s.text(left - 8, fy(v) + 4, f"{v} %" if v else "0", 12, anchor="end")
    months_axis(s, months, fx, bottom + 18)
    for window, dash in ((5, "1 6"), (15, "")):
        pts = [(fx(months.index(r["month"])), fy(r["vs_naive"])) for r in d if r["window"] == window]
        s.curve(pts, "a", 2.5, dash)
        if not dash:
            for q in pts:
                s.dot(*q, "a", 3, ring=False)


def tails(s: Svg, d: dict, x: float, y: float, w: float, h: float) -> None:
    months = [m for m, _ in d["5"]]
    s.text(x, y, "The more it saw, the fatter the tails", 15, "text", weight=600)
    s.text(x, y + 20, "Tail index ν of each monthly fit, by minutes left", 12.5)
    s.text(x, y + 46, "Lower means more shocks. A normal would be infinite.", 12.5)
    left, right, top, bottom = x + 22, x + w - 48, y + 74, y + h - 24
    fx, fy = lambda i: left + i / (len(months) - 1) * (right - left), lambda v: bottom - (v - 2) / 4 * (bottom - top)
    for v in (2, 3, 4, 5, 6):
        s.line(left, fy(v), right, fy(v), "axis" if v == 2 else "grid")
        s.text(left - 8, fy(v) + 4, str(v), 12, anchor="end")
    months_axis(s, months, fx, bottom + 18)
    for tau, up in (("14", 5), ("5", -12), ("1", 0)):
        pts = [(fx(i), fy(v)) for i, (_, v) in enumerate(d[tau])]
        s.curve(pts, "b", 2.5)
        s.dot(*pts[-1], "b")
        s.text(right + 9, pts[-1][1] + 4 - up, f"{tau} min", 12.5, "text", weight=600)


def stability(theme: dict, d: dict, phone: bool) -> str:
    if phone:
        s = Svg(340, 620, theme)
        by_month(s, d["by_month"], 4, 18, 332, 290)
        tails(s, d["tails"], 4, 348, 332, 264)
    else:
        s = Svg(830, 318, theme)
        by_month(s, d["by_month"], 4, 18, 440, 296)
        tails(s, d["tails"], 486, 18, 340, 296)
    return s.out()


def backtest(theme: dict, d: dict, phone: bool, lang: str = "en") -> str:
    if phone:
        s = Svg(340, 742, theme, lang)
        by_minute(s, d["by_minute"], 4, 18, 332, 356)
        calibration(s, d["calibration"], 4, 414, 332, 322)
    else:
        s = Svg(830, 368, theme, lang)
        by_minute(s, d["by_minute"], 4, 18, 416, 346)
        calibration(s, d["calibration"], 462, 18, 364, 346)
    return s.out()


def holdout(theme: dict, d: dict, phone: bool, lang: str = "en") -> str:
    rows, step = d["holdout"], 54 if phone else 38
    w = 340 if phone else 830
    left, right, top = (12, 328, 118) if phone else (244, 744, 104)
    bottom = top + step * len(rows)
    s = Svg(w, bottom + 46, theme, lang)
    fx = lambda v: left + (v + 16) / 30 * (right - left)
    s.text(4, 18, "The gain of the study did not come back", 15, "text", weight=600)
    s.text(4, 38, "Return per dollar of each entry rule, simulated", 12.5)
    kx, ky = 4, 64
    s.dot(kx + 9, ky - 4, "grey", 5, hollow=True)
    s.text(kx + 26, ky, "edge study, November", 13, "text")
    kx, ky = (4, 84) if phone else (214, 64)
    s.line(kx, ky - 4, kx + 18, ky - 4, "a", 3, cap="round")
    s.dot(kx + 9, ky - 4, "a", 5)
    s.text(kx + 26, ky, "7 new days, December, with 90 % interval", 13, "text")
    for v in (-15, -10, -5, 0, 5, 10):
        s.line(fx(v), top - 8, fx(v), bottom, "grid")
        s.text(fx(v), bottom + 18, f"{v:+d} %".replace("-", "−") if v else "0", 12, anchor="middle")
    s.line(fx(0), top - 8, fx(0), bottom, "soft", 1.5, "6 4")
    s.text(fx(0), bottom + 36, "break-even", 12, anchor="middle")
    for i, r in enumerate(rows):
        y = top + step * i + (38 if phone else 18)
        if phone:
            s.text(4, y - 17, r["name"], 13, "text", halo=True)
            s.text(w - 4, y - 17, signed(r["new"]), 13, "text", "end", 600, halo=True)
        else:
            s.text(4, y + 4.5, r["name"], 13.5, "text")
            s.text(w - 4, y + 4.5, signed(r["new"]), 13.5, "text", "end", 600)
        s.line(fx(r["low"]), y, fx(r["high"]), y, "a", 3, cap="round")
        if r["study"] is not None:
            s.dot(fx(r["study"]), y, "grey", 5.5, hollow=True)
        s.dot(fx(r["new"]), y, "a", 6)
    return s.out()


def charts(d: dict):
    """Every file there has to be in docs/assets, with what it has inside."""
    for theme, colours in THEMES.items():
        for size in ("wide", "tall"):
            tall = size == "tall"
            yield f"stability-{size}-{theme}.svg", stability(colours, d, tall)
            for name, draw in (("backtest", backtest), ("holdout", holdout)):
                yield f"{name}-{size}-{theme}.svg", draw(colours, d, tall)
                yield f"{name}-{size}-es-{theme}.svg", draw(colours, d, tall, "es")


def main() -> None:
    if "--data" in sys.argv:
        refresh()
    for name, svg in charts(json.loads(DATA.read_text(encoding="utf-8"))):
        (OUT / name).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
