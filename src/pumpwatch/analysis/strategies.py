"""Try thousands of buying and selling rules on the recorded prices.

With so many tries, some rules look great by luck. That is why each one is also
measured on the first and on the second half of the data: a rule that only works
on one half is noise.
"""

import csv
import itertools
import statistics

from pumpwatch.analysis.data import NoData, creator_holds, load_outcomes, snapshot
from pumpwatch.analysis.returns import Costs

ENTRIES = (0, 15, 30, 60, 180, 300)  # seconds after the launch
TAKE_PROFITS = (1.3, 1.5, 2.0, 3.0, None)
STOP_LOSSES = (0.85, 0.70, 0.50, None)
HOLDS = (30, 60, 300, None)  # seconds, None keeps until the end of the tracking
TRAILS = (0.20, 0.35, 0.50)  # fall from the top
EXITS = [
    (take_profit, stop_loss, None, hold)
    for take_profit, stop_loss, hold in itertools.product(TAKE_PROFITS, STOP_LOSSES, HOLDS)
    if take_profit or stop_loss or hold
] + [
    (take_profit, None, trail, hold)
    for take_profit, trail, hold in itertools.product((2.0, 3.0, None), TRAILS, (300, None))
]

# Price at the entry, compared to the launch
PRICES = (
    ("below 0.85", 0.0, 0.85),
    ("0.85 to 1.15", 0.85, 1.15),
    ("1.15 to 1.6", 1.15, 1.6),
    ("1.6 to 3", 1.6, 3.0),
    ("above 3", 3.0, float("inf")),
)
FILTERS = (
    ("any", lambda o, at: True),
    ("creator wins 50%+", lambda o, at: o["prior"] >= 2 and o["winrate"] >= 0.5),
    ("first launch", lambda o, at: o["prior"] == 0),
    ("creator still holds", lambda o, at: at > 0 and creator_holds(o, at)),
    ("8+ buyers", lambda o, at: snapshot(o, at).get("buyers", 0) >= 8),
    ("2x more bought than sold", lambda o, at: buys_dominate(snapshot(o, at))),
)

# Buying at the launch means racing against bots, which costs much more
LAUNCH_COSTS = (Costs(0.30, 0.35),)
LATER_COSTS = (Costs(0.03, 0.05), Costs(0.10, 0.15))
REALISTIC_ENTRY = 0.10


def add_arguments(parser):
    parser.add_argument("--min-tokens", type=int, default=150, help="ignore smaller samples")
    parser.add_argument("--top", type=int, default=15, help="number of rules to print")


def run(store, args):
    outcomes = [outcome for outcome in load_outcomes(store) if outcome.get("path")]
    results = evaluate(outcomes, args.min_tokens)
    if not results:
        raise NoData(f"Not enough tokens to try a rule on at least {args.min_tokens} of them.")

    with open(store.path("strategies.csv"), "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)

    print(f"{len(results)} rules tried on {len(outcomes)} tokens, all in strategies.csv\n")
    print(f"Best {min(args.top, len(results))}, including those that are only lucky")
    show(results[: args.top])

    solid = [rule for rule in results if is_solid(rule)]
    print(f"\nRules that make money on both halves at a realistic cost: {len(solid)}")
    show(solid[: args.top])


def evaluate(outcomes, min_tokens):
    results = []
    for entry in ENTRIES:
        trades = [Replay(outcome, entry) for outcome in outcomes]
        for (price, low, high), (name, keep) in itertools.product(PRICES, FILTERS):
            chosen = [
                trade
                for trade, outcome in zip(trades, outcomes)
                if trade.entry_price and low <= trade.entry_price < high and keep(outcome, entry)
            ]
            if len(chosen) < max(min_tokens, 2):
                continue
            for take_profit, stop_loss, trail, hold in EXITS:
                sales = [trade.sell(take_profit, stop_loss, trail, hold) for trade in chosen]
                for costs in LATER_COSTS if entry else LAUNCH_COSTS:
                    kept = (1 - costs.exit) * (1 - costs.fees) / (1 + costs.entry)
                    profits = [sale * kept - 1 for sale in sales]
                    half = len(profits) // 2
                    results.append(
                        {
                            "entry_s": entry,
                            "price": price,
                            "filter": name,
                            "take_profit": take_profit,
                            "stop_loss": stop_loss,
                            "trailing": trail,
                            "hold_s": hold,
                            "entry_cost": costs.entry,
                            "exit_cost": costs.exit,
                            "tokens": len(profits),
                            "average": round(statistics.fmean(profits), 4),
                            "first_half": round(statistics.fmean(profits[:half]), 4),
                            "second_half": round(statistics.fmean(profits[half:]), 4),
                            "winning": round(sum(p > 0 for p in profits) / len(profits), 3),
                        }
                    )
    return sorted(results, key=lambda rule: -rule["average"])


class Replay:
    """The price of one token after the entry, read once for all exit rules."""

    def __init__(self, outcome, entry):
        path = outcome["path"]
        before = [mult for at, mult in path if at <= entry]
        self.entry_price = before[-1] if before else 1.0
        scale = self.entry_price or 1.0
        after = [(at - entry, mult / scale) for at, mult in path if at > entry]

        self.take_profits, self.stop_losses, self.trails = {}, {}, {}
        top = 1.0
        for at, price in after:
            for level in TAKE_PROFITS:
                if level and price >= level:
                    self.take_profits.setdefault(level, (at, level))
            for level in STOP_LOSSES:
                if level and price <= level:
                    self.stop_losses.setdefault(level, (at, price))
            for fall in TRAILS:
                if price <= top * (1 - fall):
                    self.trails.setdefault(fall, (at, price))
            top = max(top, price)

        self.timeouts = {None: (float("inf"), outcome["final_mult"] / scale)}
        for hold in filter(None, HOLDS):
            seen = [price for at, price in after if at <= hold]
            self.timeouts[hold] = (hold, seen[-1] if seen else 1.0)

    def sell(self, take_profit, stop_loss, trail, hold):
        """Return the sale price divided by the entry price."""
        exits = [self.timeouts[hold]]
        if take_profit in self.take_profits:
            exits.insert(0, self.take_profits[take_profit])
        if stop_loss in self.stop_losses:
            exits.insert(0, self.stop_losses[stop_loss])
        if trail in self.trails:
            exits.insert(0, self.trails[trail])
        return min(exits, key=lambda exit: exit[0])[1]


def buys_dominate(snap):
    return bool(snap) and snap["buy_sol"] >= 2 * snap["sell_sol"]


def is_solid(rule):
    return (
        rule["first_half"] > 0 and rule["second_half"] > 0 and rule["entry_cost"] >= REALISTIC_ENTRY
    )


def show(rules):
    if not rules:
        return
    print(
        f"  {'entry':>6} {'price':<13}{'filter':<26}{'profit':>7}{'stop':>6}{'trail':>6}{'hold':>6}"
        f"{'cost':>10}{'tokens':>8}{'average':>9}{'1st half':>10}{'2nd half':>10}"
    )
    for rule in rules:
        cost = f"{rule['entry_cost']:.0%}/{rule['exit_cost']:.0%}"
        print(
            f"  {rule['entry_s']:>5}s {rule['price']:<13}{rule['filter']:<26}"
            f"{rule['take_profit'] or '-':>7}{rule['stop_loss'] or '-':>6}"
            f"{rule['trailing'] or '-':>6}{rule['hold_s'] or '-':>6}"
            f"{cost:>10}{rule['tokens']:>8}{rule['average']:>+9.1%}"
            f"{rule['first_half']:>+10.1%}{rule['second_half']:>+10.1%}"
        )
