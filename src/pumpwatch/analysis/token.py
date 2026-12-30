"""Everything recorded about one token: who bought it, and how it went."""

import json

from pumpwatch import config
from pumpwatch.analysis.data import read_trades, trades_between

BEFORE_LAUNCH = 5  # bundled buys can be recorded just before the launch
MOMENTS = (15, 30, 60, 180, 300, 900, 3600)
SHOWN_BUYERS = 12


def find(store, name, mint):
    """Return the last line about this token, or None."""
    wanted, found = mint.encode(), None
    try:
        with open(store.path(name), "rb") as file:
            for line in file:
                if wanted in line:
                    record = json.loads(line)
                    if record.get("mint") == mint:
                        found = record
    except (FileNotFoundError, ValueError):
        pass
    return found


def token_trades(store, mint, launched_at):
    """Return the trades of a token as [age, wallet, is_buy, sol, market cap]."""
    end = launched_at + config.EXTENDED_MINUTES * 60
    wanted = mint.encode()
    lines = (
        line for line in trades_between(store, launched_at - BEFORE_LAUNCH, end) if wanted in line
    )
    return [
        [round(max(at - launched_at, 0), 1), wallet, is_buy, sol, mcap]
        for at, _, wallet, is_buy, sol, mcap in read_trades(lines)
    ]


def biggest_buyers(trades, creator):
    """Return the wallets that put in the most, and what they got back."""
    wallets = {}
    for at, wallet, is_buy, sol, _ in trades:
        one = wallets.setdefault(
            wallet, {"wallet": wallet, "spent": 0.0, "received": 0.0, "bought_at": None}
        )
        one["spent" if is_buy else "received"] += sol
        if is_buy and one["bought_at"] is None:
            one["bought_at"] = at
    for one in wallets.values():
        one["is_creator"] = one["wallet"] == creator
        one["at_launch"] = (
            one["bought_at"] is not None and one["bought_at"] <= config.BUNDLE_SECONDS
        )
    return sorted(wallets.values(), key=lambda one: -one["spent"])[:SHOWN_BUYERS]


def moments(trades, creator, first_mcap):
    """Return the state of the token at several ages, up to its last trade."""
    last = trades[-1][0] if trades else 0
    ages = [age for age in MOMENTS if age < last] + [last]
    found, position = [], 0
    buyers, sellers, net = set(), set(), {}
    bought = sold = mcap = 0.0
    for age in ages:
        while position < len(trades) and trades[position][0] <= age:
            _, wallet, is_buy, sol, mcap = trades[position]
            (buyers if is_buy else sellers).add(wallet)
            net[wallet] = net.get(wallet, 0.0) + (sol if is_buy else -sol)
            bought, sold = (bought + sol, sold) if is_buy else (bought, sold + sol)
            position += 1
        found.append(
            {
                "age": age,
                "mult": mcap / first_mcap if mcap else 1.0,
                "buyers": len(buyers),
                "sellers": len(sellers),
                "holding": sum(
                    value > config.NET_HOLDER_SOL and wallet != creator
                    for wallet, value in net.items()
                ),
                "bought": round(bought, 2),
                "sold": round(sold, 2),
            }
        )
    return found
