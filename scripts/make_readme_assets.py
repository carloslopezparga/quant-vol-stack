"""Regenerate the charts of the README (readme_charts.py) and the page of the backtest that uses them (backtest_page.py).

    python scripts/make_readme_assets.py
"""
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "assets"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    import backtest_page
    import readme_charts

    readme_charts.main()
    backtest_page.main()
    print("written:", sorted(p.name for p in OUT.iterdir()))
