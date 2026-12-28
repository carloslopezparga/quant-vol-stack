"""The charts of the README say the same as the tables they come from."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import backtest_page  # noqa: E402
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
            for name, draw in (("backtest", rc.backtest), ("stability", rc.stability), ("holdout", rc.holdout)):
                saved = (rc.OUT / f"{name}-{size}-{theme}.svg").read_text(encoding="utf-8")
                assert saved == draw(colours, DATA, size == "tall"), f"{name}-{size}-{theme}.svg: run scripts/readme_charts.py"


def test_the_backtest_page_is_the_one_the_data_gives():
    assert backtest_page.PAGE.read_text(encoding="utf-8") == backtest_page.page(DATA), "run scripts/backtest_page.py"


def test_the_readme_tables_are_the_scores_of_the_backtest():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for window in (15, 5):
        rows = backtest_page.scores(DATA, window).split("\n")[4:]
        assert len(rows) == 5
        for row in rows:
            assert row in readme, row


def test_the_model_wins_every_month_as_the_page_says():
    months = {(r["month"], r["window"]) for r in DATA["by_month"]}
    assert len(months) == len(DATA["by_month"]) == 40
    assert min(r["vs_naive"] for r in DATA["by_month"]) > 0
    assert min(r["vs_ewma"] for r in DATA["by_month"]) > 0
    for window in (15, 5):
        total = sum(r["decisions"] for r in DATA["by_month"] if r["window"] == window)
        assert {r["decisions"] for r in DATA["summary"] if r["window"] == window} == {total}
