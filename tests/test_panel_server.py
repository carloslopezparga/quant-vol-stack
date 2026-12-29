"""The panel as the browser gets it: the page, the state and the websocket that keeps it up to date."""
import asyncio
import json
import socket

import aiohttp

from volstack.demo import DemoTrader


def test_the_page_the_state_and_what_changes():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    t = DemoTrader([("btc", "15m"), ("eth", "5m")], speed=60, port=port, seed=4)

    async def browser():
        url = f"http://127.0.0.1:{port}"
        run = asyncio.create_task(t.run(duration_s=30))
        async with aiohttp.ClientSession() as web:
            for _ in range(100):                                      # until it is listening
                try:
                    async with web.get(url) as r:
                        page = await r.text()
                    break
                except aiohttp.ClientConnectionError:
                    await asyncio.sleep(0.05)
            assert "HAR + STUDENT-T" in page
            async with web.get(url + "/glass") as r:
                assert r.status == 200
            async with web.get(url + "/api/state") as r:
                assert (await r.json())["mode"] == "demo"
            async with web.ws_connect(url + "/ws") as ws:
                first = json.loads((await ws.receive()).data)
                assert first["type"] == "full" and [m["state"]["key"] for m in first["markets"]] == ["btc-15m", "eth-5m"]
                last = max((x[0] for x in first["markets"][0]["series"]), default=0.0)
                for _ in range(6):
                    d = json.loads((await ws.receive()).data)
                    assert d["type"] == "delta"
                    new = [x[0] for x in d["markets"][0]["series"]]
                    assert all(x > last for x in new)                 # only what it did not have yet
                    last = max([last, *new])
                assert last > 0
        run.cancel()
        await asyncio.gather(run, return_exceptions=True)
    asyncio.run(browser())
