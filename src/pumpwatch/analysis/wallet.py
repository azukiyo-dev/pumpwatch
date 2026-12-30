"""Rebuild how one wallet trades from its latest transactions on Solana."""

import statistics
import time

from pumpwatch import solana
from pumpwatch.analysis.data import NoData, percentile

PAUSE = 0.3  # the public RPC refuses faster calls


def add_arguments(parser):
    parser.add_argument("address", help="address of the wallet")
    parser.add_argument("--limit", type=int, default=250, help="number of transactions to read")


def run(store, args):
    key = solana.decode_address(args.address)
    if not key:
        raise NoData(f"{args.address} is not a valid Solana address.")
    found = solana.rpc("getSignaturesForAddress", [args.address, {"limit": args.limit}]) or []
    signatures = [entry["signature"] for entry in found if not entry["err"]]
    print(f"Reading {len(signatures)} transactions, about {len(signatures) * 0.4:.0f}s...")

    trades = []
    for signature in signatures:
        trades += read_trades(signature, key)
        time.sleep(PAUSE)
    if not trades:
        raise NoData("No pump.fun trade in these transactions.")
    show(sorted(trades, key=lambda trade: trade[0]))


def read_trades(signature, key):
    options = {"commitment": "confirmed", "maxSupportedTransactionVersion": 0}
    transaction = solana.rpc("getTransaction", [signature, options])
    if not transaction or not transaction.get("meta"):
        return []
    events = map(solana.decode_trade, solana.read_events(transaction["meta"].get("logMessages")))
    return [(transaction["blockTime"], trade) for trade in events if trade and trade.wallet == key]


def show(trades):
    tokens = {}
    for at, trade in trades:
        tokens.setdefault(trade.mint, []).append((at, trade))
    buys = [trade for _, trade in trades if trade.is_buy]
    hours = (trades[-1][0] - trades[0][0]) / 3600
    print(f"\n{len(trades)} trades on {len(tokens)} tokens in {hours:.1f} hours")
    if buys:
        size = statistics.median(trade.sol for trade in buys)
        mcap = statistics.median(trade.mcap for trade in buys)
        print(f"  buys {size:.2f} SOL at a market cap of {mcap:.0f} SOL (medians)")

    closed = [position for position in map(close, tokens.values()) if position]
    if not closed:
        return
    holds = sorted(hold for hold, _, _ in closed)
    mults = sorted(mult for _, mult, _ in closed)
    profits = [profit for _, _, profit in closed]
    wins = sum(profit > 0 for profit in profits)
    print(f"  {len(closed)} positions bought then sold, {wins} with a profit")
    print(
        f"  held for {percentile(holds, 0.5):.0f}s, sold at x{percentile(mults, 0.5):.2f} (medians)"
    )
    print(f"  total: {sum(profits):+.2f} SOL")


def close(trades):
    """Return (seconds held, price multiple, profit) of a token, if it was sold."""
    buys = [(at, trade) for at, trade in trades if trade.is_buy]
    sells = [(at, trade) for at, trade in trades if not trade.is_buy]
    if not buys or not sells:
        return None
    profit = sum(t.sol for _, t in sells) - sum(t.sol for _, t in buys)
    return sells[-1][0] - buys[0][0], sells[-1][1].mcap / buys[0][1].mcap, profit
