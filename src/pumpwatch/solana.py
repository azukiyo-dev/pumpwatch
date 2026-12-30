"""Solana addresses, pump.fun events and RPC calls."""

import base64
import binascii
import json
import struct
import time
import urllib.request
from functools import lru_cache
from typing import NamedTuple

from pumpwatch import config

PUMP_PROGRAM = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
FEE_CONFIG = "8Wf5TiAheLUqBrKXeYg2JtAFFMWtKdG2BSFgqUcPVwTt"  # used by every pump.fun trade
PUMPSWAP_PROGRAM = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
POOL_MINT_OFFSET = 43  # where a PumpSwap pool account stores its token

# First 8 bytes of each event, set by the programs
TRADE_EVENT = bytes([189, 219, 127, 211, 78, 230, 97, 238])
BUY_SWAP = bytes([103, 244, 82, 31, 44, 245, 119, 119])
SELL_SWAP = bytes([62, 47, 55, 10, 165, 3, 220, 42])

LAMPORTS = 1e9
TOTAL_SUPPLY = 10**15  # every token has 1 billion units with 6 decimals
CURVE_TOKENS = 793_100_000 * 10**6  # tokens sold by the curve before the migration
VIRTUAL_TOKENS_AT_LAUNCH = 1_073_000_000_000_000
GRADUATION_MCAP = 411.0  # market cap in SOL at the migration, measured in June 2026

ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
DIGITS = {char: value for value, char in enumerate(ALPHABET)}


class Trade(NamedTuple):
    time: int
    mint: bytes
    wallet: bytes
    is_buy: bool
    sol: float
    tokens: int
    mcap: float
    virtual_tokens: int


class Curve(NamedTuple):
    mcap: float
    complete: bool
    progress: float
    in_sol: bool


def decode_address(text):
    """Return the 32 bytes of a base58 address, or None if it is not valid."""
    number = 0
    for char in text:
        if char not in DIGITS:
            return None
        number = number * 58 + DIGITS[char]
    leading_zeros = len(text) - len(text.lstrip("1"))
    if leading_zeros + (number.bit_length() + 7) // 8 != 32:
        return None
    return number.to_bytes(32, "big")


@lru_cache(maxsize=100_000)
def encode_address(raw):
    number = int.from_bytes(raw, "big")
    text = ""
    while number:
        number, digit = divmod(number, 58)
        text = ALPHABET[digit] + text
    leading_zeros = len(raw) - len(raw.lstrip(b"\0"))
    return "1" * leading_zeros + text


WRAPPED_SOL = decode_address("So11111111111111111111111111111111111111112")


def read_events(logs):
    """Yield the raw bytes of each program event found in transaction logs."""
    for line in logs or ():
        if line.startswith("Program data: "):
            try:
                yield base64.b64decode(line[14:])
            except binascii.Error:
                continue


def decode_trade(event):
    """Decode a pump.fun TradeEvent.

    Layout: id(8) mint(32) sol(8) tokens(8) is_buy(1) wallet(32) timestamp(8)
    virtual_sol(8) virtual_tokens(8)

    Tokens can also be paid with another token than SOL. Their SOL fields are
    zero, and these trades are ignored.
    """
    if len(event) < 113 or event[:8] != TRADE_EVENT:
        return None
    timestamp, virtual_sol, virtual_tokens = struct.unpack_from("<qQQ", event, 89)
    if virtual_sol == 0 or virtual_tokens == 0:
        return None
    lamports, tokens = struct.unpack_from("<QQ", event, 40)
    return Trade(
        time=timestamp,
        mint=event[8:40],
        wallet=event[57:89],
        is_buy=bool(event[56]),
        sol=lamports / LAMPORTS,
        tokens=tokens,
        mcap=virtual_sol * TOTAL_SUPPLY / virtual_tokens / LAMPORTS,
        virtual_tokens=virtual_tokens,
    )


def decode_swap(event):
    """Return (pool, market cap) for a PumpSwap trade, or None."""
    if len(event) < 152 or event[:8] not in (BUY_SWAP, SELL_SWAP):
        return None
    pool_tokens, pool_lamports = struct.unpack_from("<QQ", event, 48)
    if pool_tokens == 0:
        return None
    lamports = pool_lamports + virtual_lamports(event)
    return event[120:152], lamports * (TOTAL_SUPPLY / pool_tokens) / LAMPORTS


def virtual_lamports(event):
    """Return the part of the price that is not in the pool. It can be negative."""
    start = 392
    if event[:8] == BUY_SWAP:
        if len(event) < 405:
            return 0
        (name_length,) = struct.unpack_from("<I", event, 401)
        start = 405 + name_length + 32
    return int.from_bytes(event[start : start + 16], "little", signed=True)


def decode_curve(account):
    """Decode a bonding curve account given in base64.

    Layout: id(8) virtual_tokens(8) virtual_sol(8) real_tokens(8) real_sol(8)
    supply(8) complete(1) creator(32) mayhem(1) cashback(1) quote(32)

    The quote is the token used to pay, empty for SOL.
    """
    raw = base64.b64decode(account)
    if len(raw) < 49:
        return None
    virtual_tokens, virtual_sol, real_tokens, _, supply = struct.unpack_from("<5Q", raw, 8)
    if virtual_tokens == 0:
        return None
    return Curve(
        mcap=virtual_sol * supply / virtual_tokens / LAMPORTS,
        complete=raw[48] != 0,
        progress=clamp(1 - real_tokens / CURVE_TOKENS),
        in_sol=raw[83:115].strip(b"\0") in (b"", WRAPPED_SOL),
    )


def curve_progress(virtual_tokens):
    """Share of the curve already sold: 0 at the launch, 1 at the migration."""
    return clamp((VIRTUAL_TOKENS_AT_LAUNCH - virtual_tokens) / CURVE_TOKENS)


def clamp(value):
    return max(0.0, min(1.0, value))


def rpc_body(method, params):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}


def rpc(method, params, attempts=3):
    """Call the RPC and wait for the answer. The collector has its own async calls."""
    request = urllib.request.Request(
        config.RPC_HTTP,
        json.dumps(rpc_body(method, params)).encode(),
        {"Content-Type": "application/json"},
    )
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response).get("result")
        except OSError:
            if attempt == attempts:
                raise
            time.sleep(3 * attempt)
