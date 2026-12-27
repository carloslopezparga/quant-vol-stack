"""The charts of the README say the same as the tables they come from."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import readme_charts as rc  # noqa: E402

DATA = json.loads(rc.DATA.read_text(encoding="utf-8"))


def number(text: str) -> float:
    return float(text.replace("−", "-").replace(",", ".").strip())


def test_holdout_chart_matches_the_report():
    report = (ROOT / "reports" / "holdout.md").read_text(encoding="utf-8")
    row = re.compile(r"^\| \**([A-Z]) · .*?\| \**(.+?)\** \| \**([+−-][\d,]+) %\** \| \[(.+?), (.+?)\] \|", re.M)
    table = {m[1]: (None if "no evaluada" in m[2] else number(m[2].rstrip("% ")), *map(number, m.groups()[2:])) for m in row.finditer(report)}
    drawn = {r["name"][0]: (r["study"], r["new"], r["low"], r["high"]) for r in DATA["holdout"]}
    assert len(drawn) == 5
    assert drawn == table


def test_the_svg_files_are_the_ones_the_data_gives():
    for theme, colours in rc.THEMES.items():
        for size in ("wide", "tall"):
            for name, draw in (("backtest", rc.backtest), ("holdout", rc.holdout)):
                saved = (rc.OUT / f"{name}-{size}-{theme}.svg").read_text(encoding="utf-8")
                assert saved == draw(colours, DATA, size == "tall"), f"{name}-{size}-{theme}.svg: run scripts/readme_charts.py"
