import base64
import struct

import pytest

from pumpwatch.collector import Collector
from pumpwatch.solana import PUMP_PROGRAM, TRADE_EVENT, VIRTUAL_TOKENS_AT_LAUNCH, encode_address
from pumpwatch.store import Store

VIRTUAL_SOL = 30_000_000_000
LAUNCH_MCAP = VIRTUAL_SOL * 10**15 / VIRTUAL_TOKENS_AT_LAUNCH / 1e9


def address(number):
    return encode_address(number.to_bytes(32, "big"))


CREATOR = address(1)
MINT = address(2)
CURVE = address(3)


def trade_logs(mult=1.0, wallet=100, is_buy=True, sol=1.0, tokens=0, mint=2, sold=0.0, time=0):
    """Logs of a transaction with one trade, at the launch price times mult."""
    virtual_tokens = VIRTUAL_TOKENS_AT_LAUNCH - int(sold * 793_100_000 * 10**6)
    virtual_sol = round(LAUNCH_MCAP * mult * virtual_tokens * 1e9 / 10**15)
    event = (
        TRADE_EVENT
        + mint.to_bytes(32, "big")
        + struct.pack("<QQB", round(sol * 1e9), tokens, is_buy)
        + wallet.to_bytes(32, "big")
        + struct.pack("<qQQ", time, virtual_sol, virtual_tokens)
    )
    data = base64.b64encode(event).decode()
    return {"err": None, "logs": [f"Program {PUMP_PROGRAM} invoke", f"Program data: {data}"]}


def launch(mint=MINT, creator=CREATOR, **changes):
    return {
        "txType": "create",
        "mint": mint,
        "traderPublicKey": creator,
        "bondingCurveKey": CURVE,
        "marketCapSol": LAUNCH_MCAP,
        "symbol": "TEST",
        "name": "Test token",
        "uri": "https://example.com/token.json",
        "pool": "pump",
        **changes,
    }


class Market:
    """A collector fed by hand, with a clock that only moves when asked."""

    def __init__(self, folder):
        self.now = 1_000_000.0
        self.store = Store(folder)
        self.collector = Collector(self.store, clock=lambda: self.now)

    def launch(self, **changes):
        self.collector.on_launch_event(launch(**changes))

    def trade(self, **options):
        """The trade happened "late" seconds ago, but is only received now."""
        time = int(self.now - options.pop("late", 0))
        self.collector.on_logs(trade_logs(time=time, **options))

    def buyers(self, count, start=100, **options):
        for wallet in range(start, start + count):
            self.trade(wallet=wallet, **options)

    def wait(self, seconds):
        self.now += seconds
        self.collector.tick()

    def records(self, name):
        return list(self.store.lines(name))

    @property
    def token(self):
        return self.collector.tokens[MINT]


@pytest.fixture
def market(tmp_path):
    return Market(tmp_path)


def outcome(*path, final=None, **extra):
    """The recorded result of a token with these prices, as [seconds, multiple]."""
    path = [list(point) for point in path]
    return {
        "path": path,
        "max_mult": max(mult for _, mult in path),
        "final_mult": path[-1][1] if final is None else final,
        "prior": 0,
        "winrate": 0.0,
        **extra,
    }
