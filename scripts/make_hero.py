"""Regenerate docs/hero.svg, the README hero (1200x400, text + one curve).

The fonts are embedded as small WOFF2 subsets (only the glyphs the hero uses), because
GitHub shows README images as <img>, which cannot load web fonts from outside the file.
Syne and Instrument Sans are SIL Open Font License 1.1 (no reserved font names).

Needs, only for this script:  pip install fonttools brotli
Fonts are downloaded once from github.com/google/fonts into data/fonts/ (git-ignored).

    python scripts/make_hero.py
"""
from __future__ import annotations

import base64
import io
import math
import urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "fonts"
OUT = ROOT / "docs" / "hero.svg"
GF = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FONTS = {"syne": "syne/Syne%5Bwght%5D.ttf", "inst": "instrumentsans/InstrumentSans%5Bwdth,wght%5D.ttf"}

# design tokens (.design/DESIGN.md)
BG, INK, INK2, INK3, AMBER = "#0b0b0b", "#f2ede6", "#bdb5aa", "#a39c92", "#d9a441"
LINE_OPACITY = 0.14  # 1px stroke = rgba(242,237,230,.14)

W, H, PAD = 1200, 400, 72
TITLE = ("quant", "-", "vol", "-", "stack")
LINE1 = "HAR volatility + Student-t pricing"
LINE2 = "Paper-trading simulator for Polymarket’s 5- and 15-minute crypto Up/Down markets"
FACTS = "One HAR fit per horizon, 1–14 min  ·  fat-tailed Student-t  ·  60 s TWAP settlement"
NOTE = "Simulation only — fake money, no real orders"
LABEL_T, LABEL_N = "Student-t", "normal"


def font(key: str) -> Path:
    path = CACHE / Path(FONTS[key]).name.replace("%5B", "[").replace("%5D", "]")
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(GF + FONTS[key], path)
    return path


def static(key: str, **axes) -> TTFont:
    return instancer.instantiateVariableFont(TTFont(font(key)), axes)


def woff2(f: TTFont, text: str) -> str:
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.name_IDs = ["*"]        # keep copyright and licence records (OFL 1.1)
    opts.name_languages = ["*"]
    opts.layout_features = ["kern", "liga"]
    s = subset.Subsetter(opts)
    s.populate(text=text)
    s.subset(f)
    f.recalcTimestamp = False    # keep head.modified from the source font: same input, same bytes
    buf = io.BytesIO()
    f.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


def width(f: TTFont, text: str, px: float, tracking: float = 0.0) -> float:
    cmap, hmtx, upm = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    return sum(hmtx[cmap[ord(c)]][0] for c in text) / upm * px + tracking * (len(text) - 1)


def luminance(hex_: str) -> float:
    c = [int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def curves(x0: float, x1: float, base: float, top: float, nu: float = 4.0):
    """Unit-variance Student-t (nu) and normal densities on [-4, 4] as SVG paths."""
    k = math.sqrt(nu / (nu - 2))
    c = math.gamma((nu + 1) / 2) / (math.sqrt(nu * math.pi) * math.gamma(nu / 2))
    t = lambda z: k * c * (1 + (k * z) ** 2 / nu) ** (-(nu + 1) / 2)
    n = lambda z: math.exp(-z * z / 2) / math.sqrt(2 * math.pi)
    peak = t(0.0)
    X = lambda z: x0 + (z + 4) / 8 * (x1 - x0)
    Y = lambda d: base - d / peak * (base - top)
    zs = [-4 + 8 * i / 160 for i in range(161)]
    path = lambda f, zz: "M" + " L".join(f"{X(z):.1f},{Y(f(z)):.1f}" for z in zz)
    return path(t, zs), path(n, zs), X, Y, n


def main() -> None:
    syne = static("syne", wght=700)
    inst4 = static("inst", wght=400, wdth=100)
    inst5 = static("inst", wght=500, wdth=100)

    for fg in (INK, INK2, INK3, AMBER):  # WCAG AA for normal text
        assert contrast(fg, BG) >= 4.5, (fg, contrast(fg, BG))

    t_px, t_track = 88, -0.02 * 88
    title_w = width(syne, "".join(TITLE), t_px, t_track)
    cx0 = PAD + title_w + 52                       # curve block starts after the title
    cx1, cbase, ctop = W - PAD, 262, 104
    assert cx1 - cx0 > 200, "title too wide for the curve"
    assert PAD + width(inst4, LINE2, 20) < cx0 - 16, "line 2 runs into the curve"
    assert width(inst4, FACTS, 15) + width(inst5, NOTE, 15) + 48 < W - 2 * PAD, "bottom row overlaps"
    tpath, npath, X, Y, n = curves(cx0, cx1, cbase, ctop)

    f_syne = woff2(syne, "".join(TITLE))
    f_i4 = woff2(inst4, LINE2 + FACTS + LABEL_N)
    f_i5 = woff2(inst5, LINE1 + NOTE + LABEL_T)

    amber = lambda s: f'<tspan fill="{AMBER}">{s}</tspan>'
    title = "".join(amber(p) if p == "-" else p for p in TITLE)
    zl = 1.55
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="hero-t hero-d">
<title id="hero-t">quant-vol-stack</title>
<desc id="hero-d">{LINE1}. {LINE2.replace(chr(0x2019), "'")}. {NOTE.replace(chr(0x2014), "-")}.</desc>
<!-- Generated by scripts/make_hero.py. Embedded font subsets: Syne, Copyright 2017 The Syne Project Authors;
     Instrument Sans, Copyright 2022 The Instrument Sans Project Authors. Both under the SIL Open Font License 1.1
     (https://openfontlicense.org); the licence records are kept inside each font. -->
<style>
@font-face{{font-family:"Syne";font-weight:700;font-display:swap;src:url(data:font/woff2;base64,{f_syne}) format("woff2")}}
@font-face{{font-family:"Instrument Sans";font-weight:400;font-display:swap;src:url(data:font/woff2;base64,{f_i4}) format("woff2")}}
@font-face{{font-family:"Instrument Sans";font-weight:500;font-display:swap;src:url(data:font/woff2;base64,{f_i5}) format("woff2")}}
.d{{font-family:"Syne","Instrument Sans",ui-sans-serif,system-ui,sans-serif;font-weight:700}}
.s{{font-family:"Instrument Sans",ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}}
</style>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="18" fill="{BG}" stroke="{INK}" stroke-opacity="{LINE_OPACITY}"/>
<text class="d" x="{PAD}" y="164" font-size="{t_px}" letter-spacing="{t_track:.2f}" fill="{INK}">{title}</text>
<text class="s" x="{PAD + 2}" y="222" font-size="30" font-weight="500" fill="{INK}">{LINE1}</text>
<text class="s" x="{PAD + 2}" y="258" font-size="20" fill="{INK2}">{LINE2}</text>
<g aria-hidden="true">
<line x1="{cx0:.1f}" y1="{cbase + .5}" x2="{cx1}" y2="{cbase + .5}" stroke="{INK}" stroke-opacity="{LINE_OPACITY * 2:.2f}"/>
<path d="{npath}" fill="none" stroke="{INK}" stroke-opacity=".42" stroke-width="1.5" stroke-dasharray="3 4"/>
<path d="{tpath}" fill="none" stroke="{AMBER}" stroke-width="2" stroke-linejoin="round"/>
<text class="s" x="{X(0):.1f}" y="{ctop - 12}" font-size="14" font-weight="500" fill="{AMBER}" text-anchor="middle">{LABEL_T}</text>
<text class="s" x="{X(zl) + 10:.1f}" y="{Y(n(zl)) - 6:.1f}" font-size="14" fill="{INK3}">{LABEL_N}</text>
</g>
<line x1="{PAD}" y1="306.5" x2="{W - PAD}" y2="306.5" stroke="{INK}" stroke-opacity="{LINE_OPACITY}"/>
<text class="s" x="{PAD}" y="344" font-size="15" fill="{INK3}" xml:space="preserve">{FACTS}</text>
<text class="s" x="{W - PAD}" y="344" font-size="15" font-weight="500" fill="{AMBER}" text-anchor="end">{NOTE}</text>
</svg>
"""
    OUT.write_text(svg, encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}  {len(svg.encode()) / 1024:.1f} KiB  (title {title_w:.0f}px, curve {cx0:.0f}-{cx1})")


if __name__ == "__main__":
    main()
