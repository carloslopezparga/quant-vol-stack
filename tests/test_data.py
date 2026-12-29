"""Bars from every place they can come from: no minute missing, none repeated, whatever the unit of the clock."""
import zipfile

import numpy as np
import pandas as pd
import pytest

from volstack import data

T0 = 1_795_800_000          # seconds


def line(minute, price, unit=1000):
    return [(T0 + 60 * minute) * unit, price, price + 5, price - 5, price + 1, 2.0, "and", "more", "columns"]


def test_a_minute_that_is_missing_is_a_flat_candle(tmp_path):
    f = tmp_path / "b.csv"
    f.write_text("timestamp,open,high,low,close,volume\n" + "".join(
        f"{T0 + 60 * m},{p},{p + 5},{p - 5},{p + 1},2\n" for m, p in ((3, 103), (0, 100), (1, 101), (1, 111))))
    df = data.load_bitstamp_csv(f)
    assert list(df.index) == list(pd.date_range(pd.Timestamp(T0, unit="s", tz="UTC"), periods=4, freq="1min"))
    assert df.iloc[1].tolist() == [111, 116, 106, 112, 2]               # repeated: the last one counts
    assert df.iloc[2].tolist() == [112, 112, 112, 112, 0]               # missing: it stays at the last close, with no volume


def test_binance_files_in_milliseconds_and_in_microseconds(tmp_path):
    """Binance changed the unit of its files in 2025; some have a header and most come zipped."""
    old = tmp_path / "2024.csv"
    old.write_text("open_time,open,high,low,close,volume\n" + ",".join(map(str, line(0, 100)[:6])) + "\n")
    new = tmp_path / "2025.zip"
    with zipfile.ZipFile(new, "w") as z:
        z.writestr("2025.csv", "\n".join(",".join(map(str, line(m, 100 + m, 1_000_000))) for m in (1, 2)))
    df = data.load_binance_kline_files([old, new])
    assert df["open"].tolist() == [100, 101, 102] and df.index[0] == pd.Timestamp(T0, unit="s", tz="UTC")


def test_the_last_candles_are_asked_for_by_pages(monkeypatch):
    import requests
    asked = []

    class Answer:
        def __init__(self, rows):
            self.rows = rows

        def raise_for_status(self):
            pass

        def json(self):
            return self.rows

    def get(url, params, timeout):
        asked.append(dict(params))
        last = (params["endTime"] // 1000 - T0) // 60 if "endTime" in params else 1499
        return Answer([line(m, 100.0 + m) for m in range(last - params["limit"] + 1, last + 1)])
    monkeypatch.setattr(requests, "get", get)
    df = data.fetch_binance_recent(1500, "ETHUSDT")
    assert [(a["symbol"], a["limit"]) for a in asked] == [("ETHUSDT", 1000), ("ETHUSDT", 500)]
    assert len(df) == 1500 and np.array_equal(df["open"], 100.0 + np.arange(1500))


def test_where_one_host_says_no_the_other_is_asked(monkeypatch):
    """api.binance.com does not answer from some countries; the host of the public data does."""
    import requests
    asked = []

    class Answer:
        def __init__(self, ok):
            self.ok = ok

        def raise_for_status(self):
            if not self.ok:
                raise requests.HTTPError("451 Client Error")

        def json(self):
            return [[(T0 + s) * 1000, "1", "3", "0", str(100 + s), "9"] for s in range(3)]

    def get(url, params, timeout):
        asked.append((url.split("/")[2], params["interval"]))
        return Answer(url == working)
    monkeypatch.setattr(requests, "get", get)
    working = data.BINANCE_REST[1]
    assert data.fetch_binance_seconds(3, "BTCUSDT") == [(T0 + s + 0.999, 100.0 + s) for s in range(3)]  # its price at the end of each
    assert asked == [("data-api.binance.vision", "1s"), ("api.binance.com", "1s")]
    working = None
    with pytest.raises(requests.HTTPError):
        data.fetch_binance_seconds(3, "BTCUSDT")


def test_the_price_of_one_contract_by_hand(capsys):
    from volstack.__main__ import main
    main(["price", "--S", "60000", "--K", "60000", "--tau", "300", "--ask-up", "0.45", "--ask-down", "0.60"])
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "p_Up = 0.5000   p_Down = 0.5000"
    fee = 0.07 * 0.45 * 0.55
    assert out[1] == f"UP  : ask 0.450 + fee = {0.45 + fee:.4f}  -> edge {0.05 - fee:+.4f} per share"
    assert "edge -0.1168" in out[2]
    with pytest.raises(SystemExit):
        main(["price", "--S", "60000"])
