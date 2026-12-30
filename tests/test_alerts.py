import asyncio
import logging

import aiohttp
import pytest
from aiohttp import web
from conftest import MINT, address

from pumpwatch import alerts, config


def deliver(answers, monkeypatch):
    """Send one message to a fake Discord that gives these answers."""
    received = []

    async def answer(request):
        received.append(await request.json())
        status, body = answers.pop(0)
        return web.json_response(body, status=status)

    async def run():
        app = web.Application()
        app.router.add_post("/secret", answer)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        monkeypatch.setattr(config, "DISCORD_WEBHOOK", f"http://127.0.0.1:{port}/secret")
        queue = asyncio.Queue()
        queue.put_nowait("hello")
        async with aiohttp.ClientSession() as session:
            task = asyncio.create_task(alerts.send_all(queue, session))
            await asyncio.sleep(0.4)
            task.cancel()
        await runner.cleanup()

    asyncio.run(run())
    return received


def test_message_is_sent_without_mentions(monkeypatch):
    [message] = deliver([(200, {})], monkeypatch)
    assert message == {"content": "hello", "allowed_mentions": {"parse": []}}


def test_waits_when_discord_asks_to(monkeypatch):
    received = deliver([(429, {"retry_after": 0.05}), (200, {})], monkeypatch)
    assert len(received) == 2


def test_errors_never_show_the_secret_address(monkeypatch, caplog):
    with caplog.at_level(logging.WARNING):
        deliver([(404, {})], monkeypatch)
        monkeypatch.setattr(config, "DISCORD_WEBHOOK", "http://127.0.0.1:1/secret")

        async def run():
            queue = asyncio.Queue()
            queue.put_nowait("hello")
            async with aiohttp.ClientSession() as session:
                with pytest.raises(asyncio.TimeoutError):
                    await asyncio.wait_for(alerts.send_all(queue, session), 4)

        asyncio.run(run())
    assert "HTTP 404" in caplog.text
    assert "ClientConnectorError" in caplog.text
    assert "secret" not in caplog.text


def test_names_cannot_change_the_message():
    assert alerts.plain("@everyone **[win](http://x)**\n#") == (
        r"\@everyone \*\*\[win\]\(http\://x\)\*\* \#"
    )
    assert alerts.plain(None) == r"?"
    assert len(alerts.plain("a" * 500)) == 40


def test_pings_and_watched_wallets_are_announced(market, monkeypatch):
    monkeypatch.setattr(config, "DISCORD_WEBHOOK", "http://example.test")
    market.store.save("followed.json", [address(100)])
    market.wait(2)
    market.launch()
    market.now += 5
    market.buyers(20, mult=1.5)
    market.wait(30)
    queue = market.collector.to_announce
    texts = [queue.get_nowait() for _ in range(queue.qsize())]
    assert "bought 1.00 SOL of **TEST**" in texts[0]
    assert texts[1].startswith("**TEST** spotted 30 seconds after its launch: 20 buyers")
    assert all(f"<https://pump.fun/coin/{MINT}>" in text for text in texts)


def test_nothing_is_queued_without_a_webhook(market):
    market.launch()
    market.now += 5
    market.buyers(20, mult=1.5)
    market.wait(30)
    assert market.records("pings.jsonl")
    assert market.collector.to_announce.empty()
