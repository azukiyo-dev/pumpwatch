import base64
import struct

import pytest
from conftest import LAUNCH_MCAP, trade_logs

from pumpwatch import solana


def read_one(logs):
    return next(solana.read_events(logs["logs"]))


def test_address_round_trip():
    raw = solana.decode_address(solana.PUMP_PROGRAM)
    assert len(raw) == 32
    assert solana.encode_address(raw) == solana.PUMP_PROGRAM


def test_address_with_leading_zeros():
    assert solana.encode_address(bytes(32)) == "1" * 32
    assert solana.decode_address("1" * 32) == bytes(32)


@pytest.mark.parametrize("text", ["not an address", "0OIl", "z" * 60])
def test_invalid_address(text):
    assert solana.decode_address(text) is None


def test_decode_trade():
    trade = solana.decode_trade(read_one(trade_logs(mult=2, wallet=7, sol=1.5, tokens=42, time=99)))
    assert trade.is_buy
    assert trade.sol == 1.5
    assert trade.tokens == 42
    assert trade.time == 99
    assert trade.wallet == (7).to_bytes(32, "big")
    assert trade.mcap == pytest.approx(LAUNCH_MCAP * 2)


def test_other_events_are_ignored():
    logs = ["Program log: hello", "Program data: !!!", "Program data: AAAA"]
    assert not any(solana.decode_trade(event) for event in solana.read_events(logs))


def test_trade_paid_with_another_token_is_ignored():
    event = bytearray(read_one(trade_logs()))
    event[97:105] = bytes(8)  # no SOL reserve
    assert solana.decode_trade(bytes(event)) is None


POOL = bytes(range(32))


def make_swap(kind, virtual_quote):
    event = kind + bytes(40) + struct.pack("<QQ", 5 * 10**14, 10**11)
    event += bytes(120 - len(event)) + POOL
    if kind == solana.BUY_SWAP:
        event += bytes(401 - len(event)) + struct.pack("<I", 3) + b"buy" + bytes(32)
    else:
        event += bytes(392 - len(event))
    return event + virtual_quote.to_bytes(16, "little", signed=True)


@pytest.mark.parametrize("kind", [solana.BUY_SWAP, solana.SELL_SWAP])
@pytest.mark.parametrize(("virtual_quote", "mcap"), [(0, 200), (10**10, 220), (-(10**10), 180)])
def test_decode_swap(kind, virtual_quote, mcap):
    assert solana.decode_swap(make_swap(kind, virtual_quote)) == (POOL, pytest.approx(mcap))


def test_decode_old_or_short_swap():
    event = make_swap(solana.SELL_SWAP, 0)
    assert solana.decode_swap(event[:392]) == (POOL, pytest.approx(200))
    assert solana.decode_swap(event[:100]) is None


def make_curve(real_tokens, complete, quote=bytes(32)):
    values = (solana.VIRTUAL_TOKENS_AT_LAUNCH, 30 * 10**9, real_tokens, 0, solana.TOTAL_SUPPLY)
    raw = bytes(8) + struct.pack("<5Q?", *values, complete) + bytes(34) + quote
    return base64.b64encode(raw).decode()


def test_decode_curve():
    curve = solana.decode_curve(make_curve(solana.CURVE_TOKENS // 2, False))
    assert curve.mcap == pytest.approx(LAUNCH_MCAP)
    assert curve.progress == pytest.approx(0.5)
    assert not curve.complete
    assert curve.in_sol
    assert solana.decode_curve(make_curve(0, True)).complete
    assert solana.decode_curve(base64.b64encode(bytes(10)).decode()) is None


def test_curve_paid_with_another_token():
    assert not solana.decode_curve(make_curve(0, False, quote=bytes([7] * 32))).in_sol
    wrapped_sol = solana.decode_address("So11111111111111111111111111111111111111112")
    assert solana.decode_curve(make_curve(0, False, quote=wrapped_sol)).in_sol


def test_only_real_addresses_are_accepted():
    for text in ("", "x", "nothing", "1" * 31, "1" * 33, "0" * 32, solana.PUMP_PROGRAM[:-3]):
        assert solana.decode_address(text) is None
    assert solana.decode_address("1" * 32) == bytes(32)
    assert solana.encode_address(solana.decode_address(solana.PUMP_PROGRAM)) == solana.PUMP_PROGRAM
