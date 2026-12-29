"""How well Binance says the price that Polymarket settles on, once the gap between the two is taken off.

Polymarket's live feed of Chainlink closed on 30 November 2026, and the simulator works the price out:
the middle of Binance's book, less how far Binance has been from the official price in the last
boundaries (`volstack.feeds.OfficialPrice`). This measures how good that is and where its two numbers
come from: how many seconds Chainlink comes behind (`LAG_S`), and how much a new boundary counts
(`OfficialPrice.SMOOTH`). They are chosen on the first half of the days and tried on the second.

    python scripts/gap_study.py                 # -> reports/gap_study.md; some 15 min the first time
    python scripts/gap_study.py --from 2026-11-20 --days 2 --coins btc

Public endpoints, read only: Gamma (the official price of every 5-minute boundary) and Binance's
1-second klines. It looks at no price of any market, so it says nothing about making money. The days
of the final test (docs/EXPERIMENTS.md) are refused.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from volstack.feeds import AVERAGE_S, BOUNDARY_S, LAG_S, OfficialPrice  # noqa: E402

CACHE = ROOT / "data" / "gap_cache"
REPORT = ROOT / "reports" / "gap_study.md"
FINAL_TEST = 1797863400            # 2026-12-21 14:30 UTC: from here on, not to be looked at
LAGS = range(-2, 9)
SMOOTHS = (1.0, 0.7, 0.5, 0.35, 0.25, 0.15)
BPS = 1e4


def get(url: str):
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                return json.load(r)
        except OSError:
            if i == 4:
                raise
            time.sleep(1.0 + i)


def official(coin: str, start: int, end: int) -> dict[int, float]:
    """Boundary -> official price."""
    def some(at: list[int]) -> dict[int, float]:
        slugs = "&".join(f"slug={coin}-updown-5m-{t}" for t in at)
        found = {}
        for e in get(f"https://gamma-api.polymarket.com/events?{slugs}&limit={len(at)}&closed=true"):
            t, meta = int(e["slug"].rsplit("-", 1)[1]), e.get("eventMetadata") or {}
            for when, key in ((t, "priceToBeat"), (t + BOUNDARY_S, "finalPrice")):
                if meta.get(key):
                    found[when] = float(meta[key])
        return found
    all_of_them = list(range(start, end, BOUNDARY_S))
    with ThreadPoolExecutor(4) as pool:
        parts = pool.map(some, (all_of_them[i:i + 25] for i in range(0, len(all_of_them), 25)))
        return {t: p for part in parts for t, p in part.items()}


def seconds(coin: str, start: int, end: int) -> np.ndarray:
    """Binance's price at the end of each second from `start`."""
    def some(t: int) -> list:
        return get("https://data-api.binance.vision/api/v3/klines?interval=1s&limit=1000"
                   f"&symbol={coin.upper()}USDT&startTime={t * 1000}")
    out = np.full(end - start, np.nan)
    with ThreadPoolExecutor(6) as pool:
        for rows in pool.map(some, range(start, end, 1000)):
            for row in rows:
                if start <= (s := row[0] // 1000) < end:
                    out[s - start] = float(row[4])
    return out


def load(coin: str, start: int, end: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Boundaries, their official price in log, and the running sum of Binance's log price."""
    path, before = CACHE / f"{coin}_{start}_{end}.npz", start - 120
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        said, heard = official(coin, start, end), seconds(coin, before, end + 60)
        np.savez_compressed(path, at=np.array(sorted(said)), price=np.array([said[t] for t in sorted(said)]), heard=heard)
        print(f"{coin}: {len(said)} boundaries, {np.isnan(heard).sum()} seconds missing", flush=True)
    d = np.load(path)
    return d["at"], np.log(d["price"]), np.concatenate([[0.0], np.cumsum(np.log(d["heard"]))])


def averages(at: np.ndarray, total: np.ndarray, start: int, lag: int) -> np.ndarray:
    i = at - (start - 120) - lag
    return (total[i] - total[i - int(AVERAGE_S)]) / AVERAGE_S


def misses(gaps: np.ndarray, smooth: float) -> np.ndarray:
    """How far each boundary is from what the ones before it said, learning as `OfficialPrice` does."""
    known, out = gaps[0], [np.nan]
    for gap in gaps[1:]:
        out.append(gap - known)
        known += smooth * (gap - known)
    return np.array(out)


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.nanmean(np.square(x))))


def es(x: float, digits: int = 2) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def whole(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def day(t: float) -> str:
    return f"{dt.datetime.fromtimestamp(t, dt.UTC):%Y-%m-%d %H:%M}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="start", default="2026-11-13T14:30", help="UTC (default: %(default)s)")
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--coins", default="btc,eth,sol,xrp")
    ap.add_argument("--out", default=str(REPORT))
    args = ap.parse_args()
    start = int(dt.datetime.fromisoformat(args.start).replace(tzinfo=dt.UTC).timestamp() // BOUNDARY_S * BOUNDARY_S)
    end = start + int(args.days * 86400)
    if end > FINAL_TEST:
        raise SystemExit("Esos días son los de la prueba final (docs/EXPERIMENTS.md): no se miran.")
    coins, half = args.coins.split(","), start + (end - start) // 2
    data = {c: load(c, start, end) for c in coins}

    def score(lag: int, smooth: float, first: bool) -> dict[str, float]:
        out = {}
        for c, (at, said, total) in data.items():
            pick = at < half if first else at >= half
            out[c] = BPS * rms(misses(averages(at, total, start, lag)[pick] - said[pick], smooth))
        return out

    grid = {(lag, s): np.mean(list(score(lag, s, True).values())) for lag in LAGS for s in SMOOTHS}
    best = min(grid, key=grid.get)
    lines = [
        "# Cuánto se acerca Binance al precio con el que liquida Polymarket", "",
        f"Generado por `scripts/gap_study.py`. {day(start)} → {day(end)} UTC, {', '.join(c.upper() for c in coins)}: "
        f"{whole(sum(len(at) for at, _, _ in data.values()))} precios oficiales, uno cada 5 minutos por moneda. "
        "El precio oficial es la media de 60 s de Chainlink; el nuestro, la media de 60 s de Binance menos lo que "
        "Binance se separaba en los límites anteriores.", "",
        "## Cuántos segundos va Chainlink por detrás", "",
        "Error típico en puntos básicos (0,01 %), primera mitad de los días, contando cada límite nuevo por la mitad.", "",
        "| Retraso (s) | " + " | ".join(c.upper() for c in coins) + " |", "|---:|" + "---:|" * len(coins)]
    for lag in LAGS:
        mark = "**" if lag == best[0] else ""
        lines.append(f"| {mark}{lag}{mark} | " + " | ".join(es(x) for x in score(lag, 0.5, True).values()) + " |")
    lines += ["", "## Cuánto cuenta cada límite nuevo", "", f"Con {best[0]} s de retraso, primera mitad de los días.", "",
              "| Peso | " + " | ".join(c.upper() for c in coins) + " |", "|---:|" + "---:|" * len(coins)]
    for s in SMOOTHS:
        mark = "**" if s == best[1] else ""
        lines.append(f"| {mark}{es(s)}{mark} | " + " | ".join(es(x) for x in score(best[0], s, True).values()) + " |")
    lines += ["", f"## Con lo que usa el simulador: {LAG_S:g} s y {es(OfficialPrice.SMOOTH)}", "",
              f"Segunda mitad de los días ({day(half)} → {day(end)}), que no ha servido para elegir nada.", "",
              "| Moneda | Límites | Binance por encima (pb) | Error típico (pb) | El 95 % por debajo de | El mayor | "
              "Error / movimiento típico en 5 min | Mismo resultado que Polymarket |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for c, (at, said, total) in data.items():
        pick = at >= half
        k, gap = said[pick], averages(at, total, start, int(LAG_S))[pick] - said[pick]
        m = misses(gap, OfficialPrice.SMOOTH)
        move, ours = np.diff(k), np.diff(k) + m[1:]
        together = np.diff(at[pick]) == BOUNDARY_S
        lines.append(f"| {c.upper()} | {whole(pick.sum())} | {es(BPS * gap.min(), 1)} a {es(BPS * gap.max(), 1)} | **{es(BPS * rms(m))}** | "
                     f"{es(BPS * np.nanpercentile(abs(m), 95))} | {es(BPS * np.nanmax(abs(m)))} | "
                     f"{es(100 * rms(m) / move[together].std(), 1)} % | "
                     f"{es(100 * np.mean((ours[together] >= 0) == (move[together] >= 0)), 1)} % |")
    lines += [
        "", f"El mejor par en la primera mitad: {best[0]} s y {es(best[1])} (error medio {es(grid[best])} pb); "
        f"con un segundo más, {es(grid[best[0] + 1, best[1]])}.", "",
        "Un punto básico de BTC a 60.000 $ son 6 $. Esto mide el precio, no si se gana dinero: con el mismo precio, las "
        "reglas de entrada siguen sin un respaldo fuera de muestra ([validación](holdout.md)).", ""]
    Path(args.out).write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
