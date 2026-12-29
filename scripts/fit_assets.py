"""Fit one HAR + Student-t model per altcoin on recent Binance 1-min bars.

    python scripts/fit_assets.py --assets eth sol xrp --days 120

Writes models/model_<asset>.json, which `paper` uses only with --per-asset-models: they have not been
validated, and without that option every coin runs on BTC's models/model.json, scaled. Prints the fitted
tails (nu) and scale (c) next to BTC's so the difference is visible.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from volstack.backtest import SPECS  # noqa: E402
from volstack.data import fetch_binance_recent  # noqa: E402
from volstack.model import VolStackModel, fit_model  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", nargs="+", default=["eth", "sol", "xrp"])
    ap.add_argument("--days", type=int, default=120)
    ap.add_argument("--spec", default="ext_HAR_t")
    ap.add_argument("--out-dir", default="models")
    a = ap.parse_args()
    btc = VolStackModel.load(Path(a.out_dir) / "model.json")
    for asset in a.assets:
        t0 = time.time()
        df = fetch_binance_recent(a.days * 1440, f"{asset.upper()}USDT")
        model = fit_model(df, SPECS[a.spec])
        out = Path(a.out_dir) / f"model_{asset}.json"
        model.save(out)
        print(f"{asset}: {len(df):,} velas {df.index[0]:%Y-%m-%d} -> {df.index[-1]:%Y-%m-%d} "
              f"({time.time() - t0:.0f}s) -> {out}")
        for tau in (1, 5, 10, 14):
            print(f"   tau={tau:2d}m  R2={model.har.r2[tau]:.3f}  nu={model.tcal.nu[tau]:.2f} (BTC {btc.tcal.nu[tau]:.2f})"
                  f"  c={model.tcal.c[tau]:.3f} (BTC {btc.tcal.c[tau]:.3f})")


if __name__ == "__main__":
    main()
