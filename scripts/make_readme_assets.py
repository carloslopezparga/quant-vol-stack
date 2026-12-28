"""Regenerate the README images: the trading-terminal SVGs (make_terminal_assets.py)
and the charts of the results (readme_charts.py), with the page of the backtest that uses them (backtest_page.py).

    python scripts/make_readme_assets.py
"""
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "assets"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    import backtest_page
    import make_terminal_assets  # banner, KPI strip, results board, pipeline graph
    import readme_charts

    make_terminal_assets.main()
    readme_charts.main()
    backtest_page.main()
    print("written:", sorted(p.name for p in OUT.iterdir()))
