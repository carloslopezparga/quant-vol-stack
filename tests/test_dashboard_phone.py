"""On a phone, the letters of the dashboard are never smaller than 12 px."""
import re
from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / "volstack" / "dashboard.html").read_text(encoding="utf-8")
CSS = re.sub(r"/\*.*?\*/", "", HTML[HTML.index("<style>") + 7:HTML.index("</style>")], flags=re.S)
RULE = re.compile(r"([^{};]+)\{([^{}]*)\}")
SIZE = re.compile(r"(?:font-size:|font:(?:\w+ )?)(\d+(?:\.\d+)?)px")
# A bullet, and the letter inside the badge of each coin.
ORNAMENTS = {".ph .pt::before", ".rkr .rm i"}


def phone() -> str:
    start = CSS.index("@media (max-width:480px){")
    return CSS[start:CSS.index("\n}", start)].split("{", 1)[1]


def test_every_small_letter_grows():
    wide = CSS[:CSS.index("@media (max-width:1380px)")]
    small = {selector.strip() for selectors, body in RULE.findall(wide) for selector in selectors.split(",")
             if (size := SIZE.search(body)) and float(size[1]) < 12}
    grown = {selector.strip() for selectors, body in RULE.findall(phone()) for selector in selectors.split(",")
             if "font-size:12px" in body}
    assert small, "nothing was read"
    assert small - ORNAMENTS <= grown, f"smaller than 12 px on a phone: {sorted(small - ORNAMENTS - grown)}"


def test_the_charts_too():
    assert "PHONE.matches?Math.max(px,11):px" in HTML
