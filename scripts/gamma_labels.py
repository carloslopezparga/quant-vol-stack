"""Gamma labels for `volstack replay`: per 5-minute market, its window start, Up/Down tokens,
fee rate, official price to beat and official outcome.

The Hugging Face books only carry condition ids and token ids. Without labels the replay has to
guess which token is Up (correlation with Chainlink), when the window starts (first frame, wrong
by a whole window if the market traded before its open), the strike and the fee. Gamma knows all
of them. Read-only public endpoint; nothing is signed or sent.

    python -X utf8 scripts/gamma_labels.py --from 2026-12-14 --to 2026-12-21 --coins btc,eth,sol,xrp
    python -m volstack replay --hf-root <clone> --coin BTC --labels replay_labels/<file>.json.gz --days 2026-12-14 ...
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import edge_study as es  # noqa: E402


def label(e: dict) -> tuple[str, dict] | None:
    m = e["market"]
    cid = m.get("conditionId")
    outs = [str(o).lower() for o in (es._maybe_json(m.get("outcomes")) or [])]
    toks = [str(t) for t in (es._maybe_json(m.get("clobTokenIds")) or [])]
    if not cid or sorted(outs) != ["down", "up"] or len(toks) != 2:
        return None
    fs = es._maybe_json(m.get("feeSchedule")) or {}
    rate = float(fs.get("rate", 0.0)) if m.get("feesEnabled", True) else 0.0
    meta = e.get("eventMetadata") or {}
    y = es._outcome(e)
    ptb = meta.get("priceToBeat")
    return cid, {"slug": e["slug"], "start": int(e["slug"].rsplit("-", 1)[1]),
                 "up": toks[outs.index("up")], "down": toks[outs.index("down")], "fee_rate": rate,
                 "k": float(ptb) if ptb is not None else None,
                 "up_won": None if not np.isfinite(y) else bool(y)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="t0", required=True, help="YYYY-MM-DD (UTC, inclusive)")
    ap.add_argument("--to", dest="t1", required=True, help="YYYY-MM-DD (UTC, exclusive)")
    ap.add_argument("--coins", default="btc,eth,sol,xrp")
    ap.add_argument("--cache", default=str(ROOT / "data" / "gamma_labels_cache"),
                    help="where raw Gamma answers are kept (an edge-study / holdout cache works too)")
    ap.add_argument("--out", help="default replay_labels/updown5m_<from>_<to>.json.gz")
    a = ap.parse_args()
    es.CACHE = Path(a.cache)
    es.ASSETS = [c.strip().lower() for c in a.coins.split(",")]
    t0 = int(pd.Timestamp(a.t0, tz="UTC").timestamp())
    t1 = int(pd.Timestamp(a.t1, tz="UTC").timestamp())
    blocks = list(range(t0, t1, es.BLOCK))
    have = es.load_events() if (es.CACHE / "events").exists() else {}
    todo = [b for b in blocks if any(s not in have for s in es.slugs_for_block(b) if "-5m-" in s)]
    for i in range(0, len(todo), 5):
        es.fetch_events_chunk(todo[i:i + 5])
    ev = es.load_events()
    out, miss = {}, 0
    for b in blocks:
        for s in es.slugs_for_block(b):
            if "-5m-" not in s:
                continue
            r = label(ev[s]) if s in ev else None
            if r is None:
                miss += 1
                continue
            out[r[0]] = r[1]
    path = Path(a.out or ROOT / "replay_labels" / f"updown5m_{a.t0}_{a.t1}.json.gz")
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    n_k = sum(v["k"] is not None for v in out.values())
    n_y = sum(v["up_won"] is not None for v in out.values())
    print(f"{len(out)} markets ({miss} missing on Gamma), price to beat {n_k}, outcome {n_y} -> {path} "
          f"({path.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
