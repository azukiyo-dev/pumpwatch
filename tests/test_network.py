import asyncio
import json
import logging

import aiohttp
import pytest
from conftest import address, trade_logs
from websockets.exceptions import ConnectionClosedError


@pytest.fixture
def clock(monkeypatch):
    """Replace the real waits, so that the tests are instant."""

    class Clock:
        now = 0.0
        waits = []

    async def sleep(seconds):
        clock.waits.append(seconds)
        clock.now += seconds

    clock = Clock()
    clock.waits = []
    monkeypatch.setattr("pumpwatch.collector.time.monotonic", lambda: clock.now)
    monkeypatch.setattr("pumpwatch.collector.asyncio.sleep", sleep)
    return clock


def connect(market, clock, durations):
    """Run stay_connected with connections that last the given times."""
    durations = iter(durations)

    async def listen():
        try:
            clock.now += next(durations)
        except StopIteration:
            raise asyncio.CancelledError from None
        raise ConnectionError("cut")

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(market.collector.stay_connected("trades", listen))


def test_connects_again_at_once_after_a_cut(market, clock, caplog):
    connect(market, clock, [15, 30])
    assert clock.waits == [0.2, 0.2]
    assert caplog.records == []


def test_waits_longer_and_longer_when_the_server_is_down(market, clock, caplog):
    connect(market, clock, [0, 0, 0, 20, 0])
    assert clock.waits == [1, 2, 4, 0.2, 1]
    assert "cannot connect (ConnectionError: cut)" in caplog.text


def test_graduation_without_the_list_of_holders(market, caplog):
    async def refuse(method, params):
        raise aiohttp.ClientResponseError(None, (), status=429)

    caplog.set_level(logging.INFO)
    market.launch()
    market.collector.rpc = refuse
    for _ in range(2):
        asyncio.run(market.collector.check_holders(market.token))
    assert market.records("pings.jsonl") == []
    assert caplog.text.count("SOLANA_RPC_URL") == 1


class Socket:
    def __init__(self, messages=(), error=None):
        self.messages = iter(messages)
        self.error = error
        self.asked = []
        self.closed = False

    async def send(self, message):
        if self.error:
            raise self.error
        self.asked += json.loads(message)["params"][0]["mentions"]

    async def recv(self):
        try:
            return next(self.messages)
        except StopIteration:
            raise ConnectionClosedError(None, None) from None

    async def close(self):
        self.closed = True


def notification(market, late):
    market.now += 1
    value = {**trade_logs(time=int(market.now - late)), "signature": str(market.now)}
    message = {"method": "logsNotification", "params": {"result": {"value": value}}}
    return json.dumps(message)


def test_changes_connection_before_the_server_is_too_late(market, clock, monkeypatch):
    def messages():
        for late in (0, 0, 1, 1, 3, 4, 5):
            clock.now += 2
            yield notification(market, late)

    socket = Socket(messages())

    async def connect(*args, **options):
        return socket

    async def run():
        await market.collector.listen_to_trades()
        assert market.collector.behind > 2
        assert not socket.closed
        market.collector.trade_file.flush()
        assert len(market.records("trades.jsonl")) == 5
        await asyncio.gather(*market.collector.background)

    monkeypatch.setattr("pumpwatch.collector.websockets.connect", connect)
    asyncio.run(run())
    market.collector.save()
    assert len(market.records("trades.jsonl")) == 7
    assert socket.closed


@pytest.mark.parametrize("error", [None, ConnectionClosedError(None, None)])
def test_pool_is_followed_even_if_the_feed_is_cut(market, error):
    async def find(method, params):
        return [{"pubkey": address(77)}]

    market.launch()
    market.collector.rpc = find
    asyncio.run(market.collector.find_pool(market.token))  # not connected yet
    socket = market.collector.trade_socket = Socket(error=error)
    asyncio.run(market.collector.find_pool(market.token))
    assert market.collector.pools == {(77).to_bytes(32, "big"): market.token}
    assert socket.asked == ([] if error else [address(77)])
