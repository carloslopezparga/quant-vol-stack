"""The cells for the web add up to the figures of the README."""
import importlib.util
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("web_backtest", ROOT / "scripts/web_backtest.py")
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)

CELLS = json.loads((ROOT / "docs/assets/backtest_cells.json").read_text(encoding="utf-8"))
CHARTS = json.loads((ROOT / "docs/assets/readme_charts.json").read_text(encoding="utf-8"))
LOSS = {"ext_HAR_t": 3, "naive_gauss": 4, "ewma_gauss": 5}


def add(cells):
    decisions = sum(sum(cell[6][0]) for cell in cells)
    return decisions, {name: sum(cell[i] for cell in cells) for name, i in LOSS.items()}


def test_every_window_minute_and_month_has_its_cell():
    assert len(CELLS["months"]) == 20
    assert len({tuple(cell[:3]) for cell in CELLS["cells"]}) == len(CELLS["cells"]) == (4 + 14) * 20
    assert CELLS["span"] == CHARTS["span"]


@pytest.mark.parametrize("window", [5, 15])
def test_the_cells_of_a_window_are_the_table_of_the_readme(window):
    decisions, losses = add([cell for cell in CELLS["cells"] if cell[0] == window])
    for row in CHARTS["summary"]:
        if row["window"] == window and row["model"] in LOSS:
            assert decisions == row["decisions"]
            assert losses[row["model"]] / decisions == pytest.approx(row["logloss"], abs=6e-5)


def test_the_cells_of_a_month_are_its_line_in_the_backtest():
    groups = defaultdict(list)
    for cell in CELLS["cells"]:
        groups[CELLS["months"][cell[2]], cell[0]].append(cell)
    for row in CHARTS["by_month"]:
        decisions, losses = add(groups[row["month"], row["window"]])
        assert decisions == row["decisions"]
        for other, key in (("naive_gauss", "vs_naive"), ("ewma_gauss", "vs_ewma")):
            assert (1 - losses["ext_HAR_t"] / losses[other]) * 100 == pytest.approx(row[key], abs=0.02)


def test_model_and_naive_judge_the_same_decisions():
    for cell in CELLS["cells"]:
        for part in cell[6:]:
            assert sum(part[0]) == sum(cell[6][0]) and sum(part[1]) == sum(cell[6][1])
            assert all(hits <= n for n, hits in zip(part[0], part[1]))


def test_a_cell_is_the_sum_of_its_decisions():
    rows = pd.DataFrame({
        "time": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-02-01"], utc=True), "window": 5, "tau": [1, 1, 1],
        "y": [1.0, 0.0, 1.0], "ext_HAR_t": [0.975, 0.21, 1.0], "naive_gauss": [0.5, 0.5, 0.5], "ewma_gauss": [0.6, 0.4, 0.9]})
    january, february = web.cells(rows)["cells"]
    assert january[:3] == [5, 1, 0] and february[:3] == [5, 1, 1]
    assert january[3] == round(-np.log(0.975) - np.log(0.79), 2)
    n, hits, place = january[6]
    assert (n[19], hits[19], place[19]) == (1, 1, 50) and (n[4], hits[4], place[4]) == (1, 0, 20)
    assert february[6][0][19] == 1          # a certainty belongs to the last tranche
