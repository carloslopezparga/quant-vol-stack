"""The recorded demo is what the panel expects: repeatable, marked as made up, and with times it can move."""
import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import record_demo as rd  # noqa: E402

MESSAGES = rd.record(seconds=6, before_s=200)       # two settlements before and a few seconds after


def numbers(v):
    if isinstance(v, dict):
        v = list(v.values())
    if isinstance(v, list):
        for x in v:
            yield from numbers(x)
    elif isinstance(v, (int, float)) and not isinstance(v, bool):
        yield v


def test_the_same_seed_gives_the_same_recording():
    assert rd.pack(MESSAGES) == rd.pack(rd.record(seconds=6, before_s=200))


def test_it_is_what_the_websocket_sends_and_says_that_it_is_made_up():
    first, *rest = json.loads(gzip.decompress(rd.pack(MESSAGES)))
    assert (first["type"], first["mode"]) == ("full", "demo")
    assert {m["type"] for m in rest} == {"delta"} and len(rest) == 6 / 0.25 / rd.EVERY
    assert [round(b["now"] - a["now"], 6) for a, b in zip([first, *rest], rest)] == [0.5] * len(rest)
    assert len(first["settlements"]) > 0 and len(first["markets"]) == len(rd.MARKETS)


def test_the_panel_can_tell_the_times_from_the_rest():
    """It moves every number that is less than a day away from the first message."""
    t0 = MESSAGES[0]["now"]
    for v in numbers(MESSAGES):
        assert abs(v - t0) < 3600 or v < 1e9


def test_the_page_is_the_panel_with_a_recording_to_play():
    html = rd.page()
    assert 'data-replay="frames.json.gz"' in html
    assert "document.documentElement.dataset.replay" in html
    assert 'name="robots" content="noindex"' in html
    for have, want in rd.EXTRA:
        html = html.replace(want, have)
    assert html == rd.DASHBOARD_HTML.read_text(encoding="utf-8")
