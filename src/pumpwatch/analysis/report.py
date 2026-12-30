"""What happened to the tokens, and what buying all of them would have returned."""

import statistics

from pumpwatch.analysis.data import load_outcomes, percentile, snapshot
from pumpwatch.analysis.returns import Costs, average_return, returns
from pumpwatch.config import SNAPSHOT_SECONDS

STOP_LOSSES = (0.95, 0.85, 0.70, 0.50)
COST_LEVELS = (Costs(0, 0), Costs(0.10, 0.15), Costs(0.30, 0.35), Costs(0.50, 0.50))


def add_arguments(parser):
    default = Costs()
    parser.add_argument("--take-profit", type=float, default=3.0, help="sell at this multiple")
    for name, value, text in (
        ("--entry-cost", default.entry, "how much more you pay than the price, 0.3 for 30%%"),
        ("--exit-cost", default.exit, "how much less you get than the price"),
        ("--fees", default.fees, "fees of the buy and of the sale together"),
    ):
        parser.add_argument(name, type=float, default=value, help=f"{text} (%(default)s)")


def run(store, args):
    outcomes = load_outcomes(store)
    costs = Costs(args.entry_cost, args.exit_cost, args.fees)
    candidates = [outcome for outcome in outcomes if outcome["candidate"]]

    describe("Every token", outcomes, args.take_profit, costs)
    describe("Without known spammers", candidates, args.take_profit, costs)

    print("\nSame trades with other costs (without known spammers)")
    for level in COST_LEVELS:
        level = level._replace(fees=args.fees)
        result = average_return(candidates, args.take_profit, level)
        print(f"  entry +{level.entry:.0%}, exit -{level.exit:.0%}: {result:+.1%} per trade")


def describe(title, outcomes, take_profit, costs):
    total = len(outcomes)
    print(f"\n{title}: {total} tokens")
    if not total:
        return
    migrated = sum(outcome["migrated"] for outcome in outcomes)
    wins = sum(outcome["win"] for outcome in outcomes)
    print(f"  migrated: {migrated} ({migrated / total:.1%})")
    print(f"  real wins (migrated, or doubled by real buyers): {wins} ({wins / total:.1%})")

    for seconds in SNAPSHOT_SECONDS:
        mults = [snapshot(outcome, seconds).get("mult") for outcome in outcomes]
        mults = [mult for mult in mults if mult is not None]
        if mults:
            print(f"  median price after {seconds:>3}s: x{statistics.median(mults):.2f}")

    best = statistics.median(outcome["max_mult"] for outcome in outcomes)
    print(f"  median best price: x{best:.2f}")
    peaks = sorted(outcome["t_max_s"] for outcome in outcomes if outcome["t_max_s"])
    if peaks:
        middle, late = percentile(peaks, 0.5), percentile(peaks, 0.9)
        print(f"  best price reached after: {middle:.0f}s (median), {late:.0f}s (90% of tokens)")

    traded = [outcome["path"] for outcome in outcomes if len(outcome.get("path") or ()) >= 2]
    if traded:
        cliffs = sum(has_cliff(path) for path in traded)
        print(
            f"  lost 30% or more in a single trade: {cliffs} of {len(traded)} "
            f"({cliffs / len(traded):.0%}), a stop loss does not protect from that"
        )

    results = returns(outcomes, take_profit, costs)
    losing = sum(result < 0 for result in results) / total
    print(
        f"  buying each one and selling at x{take_profit:g} or at the end: "
        f"{statistics.mean(results):+.1%} per trade, {losing:.0%} of trades lose money"
    )
    for stop_loss in STOP_LOSSES:
        result = average_return(outcomes, take_profit, costs, stop_loss)
        print(f"    with a stop loss at x{stop_loss:.2f}: {result:+.1%}")


def has_cliff(path):
    return any(after[1] / before[1] <= 0.70 for before, after in zip(path, path[1:]) if before[1])
