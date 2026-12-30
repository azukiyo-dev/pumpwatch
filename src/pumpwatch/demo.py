"""Replay a real recording of pump.fun, to try pumpwatch without waiting.

The first hour is replayed at once, so there is already something to look at. The
rest arrives at its real speed, like a live market.
"""

import asyncio
import gzip
import heapq
import json
import math
import time
from importlib.resources import files
from itertools import accumulate, count

from pumpwatch import config
from pumpwatch.collector import Collector
from pumpwatch.solana import LAMPORTS, TOTAL_SUPPLY, VIRTUAL_TOKENS_AT_LAUNCH, Trade, decode_address

FIRST_SECONDS = 60 * 60
VIRTUAL_LAMPORTS_AT_LAUNCH = 30 * LAMPORTS


class DemoCollector(Collector):
    def trade_time(self, trade):
        return self.clock()  # nothing is late here


class Demo:
    def __init__(self, store):
        packed = files("pumpwatch").joinpath("demo.json.gz").read_bytes()
        self.data = json.loads(gzip.decompress(packed))
        self.length = self.data["minutes"] * 60
        self.now = self.start = time.time() - FIRST_SECONDS
        self.collector = DemoCollector(store, clock=lambda: self.now)
        self.collector.note = f"Demo recorded on {self.data['recorded']}"
        self.events = self.read_events()
        self.waiting = None

    def read_events(self):
        """Yield (second, action, argument) in order."""
        launches = self.data["launches"]
        keys = [decode_address(launch[1]) for launch in launches]
        wallets = [decode_address(wallet) for wallet in self.data["wallets"]]
        gaps, tokens, sides, amounts, prices = self.data["trades"]
        collector = self.collector

        def trades():
            moments = accumulate(gaps)
            for at, token, side, sol, price in zip(moments, tokens, sides, amounts, prices):
                trade = make_trade(
                    keys[token], wallets[side // 2], side % 2, sol / 1e4, price / 100
                )
                yield at / 10, 0, collector.on_trade, trade

        def created():
            for at, mint, creator, *details in launches:
                launch = make_launch(mint, self.data["creators"][creator], *details)
                yield at, 1, collector.on_launch_event, launch

        def migrated():
            for at, token in self.data["migrations"]:
                yield (
                    at,
                    2,
                    collector.on_launch_event,
                    {"txType": "migrate", "mint": launches[token][1]},
                )

        def ticks():
            for number in count():
                yield number * config.TICK_SECONDS, 3, lambda _: collector.tick(), None

        for at, _, action, value in heapq.merge(
            trades(), created(), migrated(), ticks(), key=lambda event: event[:2]
        ):
            yield at, action, value

    def play_until(self, second):
        """Play the events up to this moment of the recording."""
        while True:
            at, action, value = self.waiting or next(self.events)
            if at > second:
                self.waiting = (at, action, value)
                self.now = self.start + second
                return
            self.waiting = None
            self.now = self.start + at
            action(value)

    def catch_up(self):
        """Replay the first hour, without writing the state at every step."""
        collector = self.collector
        save_live, save_status, save = collector.save_live, collector.save_status, collector.save
        collector.save_live = collector.save = lambda: None
        collector.save_status = lambda now: None
        self.play_until(FIRST_SECONDS)
        collector.save_live, collector.save_status, collector.save = save_live, save_status, save
        collector.save()
        collector.tick()

    async def run(self):
        ended = False
        while True:
            second = time.time() - self.start
            self.play_until(second)
            if second > self.length and not ended:
                ended = True
                self.collector.note += ", now finished"
            await asyncio.sleep(0.25)

    def close(self):
        if self.collector.trade_file:
            self.collector.trade_file.close()


def make_trade(mint, wallet, is_buy, sol, mcap):
    """Rebuild a trade: the amount of tokens is known from the shape of the curve."""
    constant = VIRTUAL_LAMPORTS_AT_LAUNCH * VIRTUAL_TOKENS_AT_LAUNCH
    virtual_tokens = math.sqrt(constant * TOTAL_SUPPLY / (mcap * LAMPORTS))
    virtual_lamports = constant / virtual_tokens
    return Trade(
        time=0,
        mint=mint,
        wallet=wallet,
        is_buy=bool(is_buy),
        sol=sol,
        tokens=round(sol * LAMPORTS / virtual_lamports * virtual_tokens),
        mcap=mcap,
        virtual_tokens=round(virtual_tokens),
    )


def make_launch(mint, creator, symbol, name, sol, mcap):
    return {
        "txType": "create",
        "mint": mint,
        "traderPublicKey": creator,
        "bondingCurveKey": mint,  # the real one is not needed
        "symbol": symbol,
        "name": name,
        "solAmount": sol,
        "marketCapSol": mcap,
        "pool": "pump",
    }
