"""The panel without a server: the demo mode, recorded, in two files that any web page can host.

    python scripts/record_demo.py out/panel      # panel.html and frames.json.gz

It is the same panel (volstack/dashboard.html) and the same made-up markets as `python -m volstack demo --speed 10`,
with the clock in hand: twenty minutes go by first, so that there is something to see, and then three are recorded,
two messages per second. The panel plays them in a loop, moved to the time it is.

The seed is the one whose made-up account stays closest to where it started: nobody should read a gain in it.
"""
from __future__ import annotations

import argparse
import contextlib
import gzip
import io
import json
import random
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from volstack.demo import DemoTrader  # noqa: E402
from volstack.paper import DASHBOARD_HTML, TICK_S  # noqa: E402

MARKETS = [("btc", "15m"), ("btc", "5m"), ("eth", "15m"), ("sol", "15m"), ("xrp", "15m")]
BEGIN = 1_700_000_100.0         # any moment will do: the panel moves the times to when it is seen
BEFORE_S, SECONDS, EVERY = 20 * 60, 180, 2      # EVERY: a message every so many ticks
SEED = 25


def record(seed: int = SEED, seconds: float = SECONDS, before_s: float = BEFORE_S) -> list[dict]:
    """The messages the panel would have got through its websocket: the first one, whole; then, what changes."""
    now = BEGIN
    with patch("time.time", lambda: now), contextlib.redirect_stdout(io.StringIO()):
        random.seed(seed)
        t = DemoTrader(MARKETS, speed=10, port=None, seed=seed)
        t.account.created = now

        def tick():
            nonlocal now
            now += TICK_S
            t.demo_tick(now)

        for _ in range(int(before_s / TICK_S)):
            tick()
        messages = [t.snapshot()]
        cursor = t.cursor(messages[0])
        for k in range(1, int(seconds / TICK_S) + 1):
            tick()
            if k % EVERY == 0:
                messages.append(t.delta(cursor))
        messages = json.loads(json.dumps(messages, default=str))      # as they travel
    shutil.rmtree(t.out.parent, ignore_errors=True)
    return messages


def pack(messages: list[dict]) -> bytes:
    return gzip.compress(json.dumps(messages, separators=(",", ":")).encode(), 9, mtime=0)


# What the page has that the panel does not: where the recording is, and that search engines leave it alone,
# because out of the page the numbers no longer say that they are made up.
EXTRA = [('<html lang="es">', '<html lang="es" data-replay="frames.json.gz">'),
         ('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="robots" content="noindex">')]


def page() -> str:
    html = DASHBOARD_HTML.read_text(encoding="utf-8")
    for have, want in EXTRA:
        assert html.count(have) == 1, have
        html = html.replace(have, want)
    return html


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("out", type=Path)
    p.add_argument("--seed", type=int, default=SEED)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    messages = record(a.seed)
    frames = pack(messages)
    (a.out / "frames.json.gz").write_bytes(frames)
    (a.out / "panel.html").write_text(page(), encoding="utf-8")
    print(f"{len(messages)} messages, {len(frames) / 1000:.0f} kB; account {messages[0]['account']['pnl']:+.0f} → "
          f"{messages[-1]['account']['pnl']:+.0f} of {messages[0]['account']['start']:.0f}")


if __name__ == "__main__":
    main()
