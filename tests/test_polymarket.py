"""What is read from Polymarket's public pages, with the answers it gives (and the ones it gives when there is nothing yet)."""
import asyncio

import pytest

from volstack import polymarket as pm

SLUG = "btc-updown-15m-1795800600"
MARKET = {"conditionId": "0xabc", "question": "Bitcoin Up or Down", "outcomes": '["Down", "Up"]', "clobTokenIds": '["d", "u"]',
          "feeSchedule": {"rate": 0.05, "exponent": 1, "takerOnly": True}, "feesEnabled": True}


class Session:
    """`get(url)` answers with what `pages` has for the end of the address: (status, content)."""
    def __init__(self, **pages):
        self.pages, self.asked = pages, []

    def get(self, url, params=None):
        self.asked.append((url, params))
        status, content = self.pages[url.rsplit("/", 1)[-1].split("-")[0]]

        class Answer:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def json(self):
                return content

            def raise_for_status(self):
                if status >= 400:
                    raise RuntimeError(status)
        Answer.status = status
        return Answer()


def ask(fn, content, *args, status=200, page="btc"):
    s = Session(**{page: (status, content)})
    return asyncio.run(fn(s, *args)), s.asked


def test_the_market_of_a_window():
    m, asked = ask(pm.fetch_market, MARKET, "BTC", "15m", 1795800600)
    assert asked == [(f"{pm.GAMMA}/markets/slug/{SLUG}", None)]
    assert (m.up_token, m.down_token, m.start_ts, m.end_ts, m.fee_rate) == ("u", "d", 1795800600, 1795801500, 0.05)
    assert ask(pm.fetch_market, [MARKET], "btc", "15m", 1795800600)[0] == m        # a list of one says the same
    assert ask(pm.fetch_market, [], "btc", "15m", 1795800600)[0] is None           # not listed yet
    assert ask(pm.fetch_market, None, "btc", "15m", 1795800600, status=404)[0] is None


def test_the_book_comes_in_order_and_without_empty_levels():
    book = {"timestamp": "1795800700123", "asks": [{"price": "0.55", "size": "10"}, {"price": "0.52", "size": "7"}, {"price": "0.51", "size": "0"}],
            "bids": [{"price": "0.40", "size": "3"}, {"price": "0.48", "size": "5"}]}
    b, asked = ask(pm.fetch_book, book, "u", page="book")
    assert asked == [(f"{pm.CLOB}/book", {"token_id": "u"})]
    assert b.asks == [(0.52, 7.0), (0.55, 10.0)] and b.bids == [(0.48, 5.0), (0.40, 3.0)] and b.ts == 1795800700.123
    with pytest.raises(RuntimeError):
        ask(pm.fetch_book, {}, "u", page="book", status=500)


@pytest.mark.parametrize("closed, prices, status, result", [
    (True, '["0", "1"]', 200, True),
    (True, '["1", "0"]', 200, False),
    (True, '["0.5", "0.5"]', 200, None),          # closed and still without an owner
    (False, '["0.01", "0.99"]', 200, None),       # it looks decided, but it is only the price
    (True, None, 200, None),
    (True, '["0", "1"]', 502, None),
])
def test_a_result_counts_only_when_it_is_official(closed, prices, status, result):
    m = {**MARKET, "closed": closed, "outcomePrices": prices}
    assert ask(pm.fetch_resolution, m, SLUG, status=status)[0] is result
    assert ask(pm.fetch_resolution, [m], SLUG, status=status)[0] is result


def test_the_official_price_of_a_boundary():
    """It is said twice, by the window that starts there and by the one that ends there, and by the ones of 5 and of 15 minutes."""
    t = 1795800600
    events = [{"slug": SLUG, "eventMetadata": {"priceToBeat": 60010.5}},
              {"slug": f"btc-updown-5m-{t}", "eventMetadata": {"finalPrice": "60099.9"}},             # of the end of that window: it is t + 300
              {"slug": f"btc-updown-5m-{t}", "eventMetadata": None}]
    got, asked = ask(pm.fetch_official_prices, events, "BTC", [t, t + 300], page="events")
    assert got == {t: 60010.5, t + 300: 60099.9}
    slugs = [v for k, v in asked[0][1] if k == "slug"]
    assert slugs == [f"btc-updown-5m-{t}", f"btc-updown-5m-{t - 300}", SLUG, f"btc-updown-15m-{t - 900}", f"btc-updown-5m-{t + 300}"]
    assert ask(pm.fetch_official_prices, [], "btc", [t], page="events")[0] == {}
    assert ask(pm.fetch_official_prices, None, "btc", [t], page="events", status=500)[0] == {}


def test_what_is_about_to_change_is_asked_for_at_an_address_of_its_own(monkeypatch):
    """Gamma's answers are kept for five minutes on the way, by address: the same one would give the old answer."""
    for page, content, fn, args in (("events", [], pm.fetch_official_prices, ("btc", [1795800600])), ("btc", MARKET, pm.fetch_resolution, (SLUG,))):
        times = []
        for ns in (1_795_800_625_000_000_000, 1_795_800_630_000_000_000):
            monkeypatch.setattr(pm.time, "time_ns", lambda ns=ns: ns)
            times.append(dict(ask(fn, content, *args, page=page)[1][0][1])["at"])
        assert times == [1_795_800_625_000, 1_795_800_630_000]
