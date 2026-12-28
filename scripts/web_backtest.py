"""The backtest in small sums, for a page that adds them up in the browser.

    python scripts/web_backtest.py            # reports/backtest.pkl -> docs/assets/backtest_cells.json

The backtest is a table of 1.5 million decisions. This keeps 360 cells of it: one for each kind of window, minute left
and month. A cell holds sums, not averages, so any group of cells adds up to exactly what the whole table would say:

    [window, minutes left, month, log loss of the model, of naive, of EWMA, model by tranche, naive by tranche]

The log losses are sums over the decisions of the cell. "By tranche" is what a calibration chart needs: for each twentieth
of what was said (0-5 %, 5-10 %…), how many decisions, how many of them ended Up, and where in the tranche their mean
falls, from 0 to 99.
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TRANCHES = 20
MODEL, NAIVE, EWMA = "ext_HAR_t", "naive_gauss", "ewma_gauss"


def log_loss(said: np.ndarray, up: np.ndarray) -> np.ndarray:
    p = np.clip(said, 1e-6, 1 - 1e-6)
    return -(up * np.log(p) + (1 - up) * np.log(1 - p))


def tranches(said: np.ndarray, up: np.ndarray) -> list[list[int]]:
    which = np.minimum((said * TRANCHES).astype(int), TRANCHES - 1)
    n = np.bincount(which, minlength=TRANCHES)
    hits = np.bincount(which, weights=up, minlength=TRANCHES)
    mean = np.bincount(which, weights=said, minlength=TRANCHES) / np.maximum(n, 1)
    place = np.clip((mean * TRANCHES - np.arange(TRANCHES)) * 100, 0, 99)
    return [n.tolist(), hits.astype(int).tolist(), np.where(n, place, 0).astype(int).tolist()]


def cells(rows) -> dict:
    months = rows["time"].dt.strftime("%Y-%m")
    names = sorted(months.unique())
    out = []
    for (window, tau, month), group in rows.groupby(["window", "tau", months]):
        up = group["y"].to_numpy()
        losses = [round(float(log_loss(group[name].to_numpy(), up).sum()), 2) for name in (MODEL, NAIVE, EWMA)]
        out.append([int(window), int(tau), names.index(month), *losses,
                    tranches(group[MODEL].to_numpy(), up), tranches(group[NAIVE].to_numpy(), up)])
    return {"span": [rows["time"].min().strftime("%Y-%m-%d"), rows["time"].max().strftime("%Y-%m-%d")],
            "months": names, "cells": out}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=ROOT / "reports/backtest.pkl")
    ap.add_argument("--out", default=ROOT / "docs/assets/backtest_cells.json")
    args = ap.parse_args()
    with open(args.data, "rb") as f:
        found = cells(pickle.load(f).rows)
    head = json.dumps({k: v for k, v in found.items() if k != "cells"})[:-1]
    lines = ",\n".join(json.dumps(cell, separators=(",", ":")) for cell in found["cells"])
    Path(args.out).write_text(f'{head}, "cells": [\n{lines}\n]}}\n', encoding="utf-8")
    print(f"{len(found['cells'])} cells, {Path(args.out).stat().st_size / 1000:.0f} kB: {args.out}")


if __name__ == "__main__":
    main()
