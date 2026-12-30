"""Who really makes money, and do any of them buy slowly enough to be copied?

The profit is the SOL received minus the SOL spent. Tokens that were not sold
count as zero, so the result of people who hold for long is underestimated.
"""

import statistics
from dataclasses import dataclass

from pumpwatch.analysis.data import NoData, percentile

SLOW_SECONDS = 30


@dataclass(slots=True)
class Position:
    spent: float = 0.0
    received: float = 0.0
    bought_at: float | None = None
    sold_at: float | None = None


@dataclass
class Wallet:
    address: str
    tokens: int
    profit: float
    delay: float  # median time between the launch and the first buy
    hold: float | None  # median time between the first buy and the last sale
    winning: float  # share of the sold tokens that made a profit
    spent: float


def add_arguments(parser):
    parser.add_argument("--min-tokens", type=int, default=10, help="ignore less active wallets")
    parser.add_argument("--top", type=int, default=15, help="number of wallets to print")


def run(store, args):
    launches = {r["mint"]: r["unix"] for r in store.lines("creations.jsonl")}
    positions = read_positions(store.lines("trades.jsonl"))
    if not positions:
        raise NoData(f"No trade in {store.folder} yet.")
    wallets = summarize(positions, launches, args.min_tokens)
    if not wallets:
        raise NoData(f"No wallet traded {args.min_tokens} tokens or more.")

    winners = [wallet for wallet in wallets if wallet.profit > 0]
    slow = [wallet for wallet in wallets if wallet.delay > SLOW_SECONDS]
    slow_winners = [wallet for wallet in slow if wallet.profit > 0.5]
    print(f"{len(positions)} wallets, {len(wallets)} with {args.min_tokens} tokens or more")
    print(f"  {len(winners)} made money ({len(winners) / len(wallets):.0%})")
    print(
        f"  {len(slow)} usually buy more than {SLOW_SECONDS}s after the launch, "
        f"{len(slow_winners)} of them made over 0.5 SOL"
    )
    show("Most profitable", wallets[: args.top])
    show(f"Most profitable that buy after {SLOW_SECONDS}s", slow_winners[: args.top])
    show_watched(list(store.lines("watched_trades.jsonl")), launches)


def read_positions(trades):
    """Group the trades by wallet, then by token."""
    positions = {}
    for at, mint, wallet, is_buy, sol, _ in trades:
        position = positions.setdefault(wallet, {}).setdefault(mint, Position())
        if is_buy:
            position.spent += sol
            if position.bought_at is None:
                position.bought_at = at
        else:
            position.received += sol
            position.sold_at = at
    return positions


def summarize(positions, launches, min_tokens):
    wallets = []
    for address, tokens in positions.items():
        if len(tokens) < min_tokens:
            continue
        bought = [(mint, p) for mint, p in tokens.items() if p.bought_at is not None]
        closed = [p for _, p in bought if p.received > 0]
        delays = [p.bought_at - launches[mint] for mint, p in bought if mint in launches]
        if len(closed) < min_tokens // 2 or not delays:
            continue
        holds = [p.sold_at - p.bought_at for p in closed]
        wallets.append(
            Wallet(
                address=address,
                tokens=len(tokens),
                profit=sum(p.received - p.spent for p in tokens.values()),
                delay=statistics.median(delays),
                hold=statistics.median(holds) if holds else None,
                winning=sum(p.received > p.spent for p in closed) / max(len(closed), 1),
                spent=sum(p.spent for p in tokens.values()),
            )
        )
    return sorted(wallets, key=lambda wallet: -wallet.profit)


def show(title, wallets):
    if not wallets:
        return
    print(f"\n{title}\n  {'wallet':<46}{'tokens':>7}{'profit':>13}{'buys after':>12}{'holds':>8}")
    for wallet in wallets:
        hold = "?" if wallet.hold is None else f"{wallet.hold:.0f}s"
        print(
            f"  {wallet.address:<46}{wallet.tokens:>7}{wallet.profit:>+9.2f} SOL"
            f"{wallet.delay:>11.1f}s{hold:>8}"
        )


def show_watched(trades, launches):
    buys = [trade for trade in trades if trade["side"] == "buy"]
    delays = sorted(t["unix"] - launches[t["mint"]] for t in buys if t["mint"] in launches)
    if delays:
        middle, slow = percentile(delays, 0.5), percentile(delays, 0.9)
        print(f"\nWatched wallets: {len(trades)} trades, {len(buys)} buys")
        print(f"  they buy {middle:.1f}s after the launch (median), {slow:.1f}s at most in 90%")
