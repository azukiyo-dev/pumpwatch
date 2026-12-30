"""Does it help to look at what the creator launched before?"""

import statistics

from pumpwatch.analysis.data import load_outcomes
from pumpwatch.analysis.report import COST_LEVELS
from pumpwatch.analysis.returns import average_return

MIN_TOKENS = 30
GROUPS = (
    ("everyone", lambda o: True),
    ("first launch", lambda o: o["prior"] == 0),
    ("2+ launches", lambda o: o["prior"] >= 2),
    ("2+ launches, at least one win", lambda o: o["prior"] >= 2 and o["winrate"] > 0),
    ("2+ launches, 50% wins", lambda o: o["prior"] >= 2 and o["winrate"] >= 0.5),
    ("3+ launches, 50% wins", lambda o: o["prior"] >= 3 and o["winrate"] >= 0.5),
    ("2+ launches, 80% wins", lambda o: o["prior"] >= 2 and o["winrate"] >= 0.8),
    ("5+ launches, 80% wins", lambda o: o["prior"] >= 5 and o["winrate"] >= 0.8),
)


def add_arguments(parser):
    parser.add_argument("--take-profit", type=float, default=3.0, help="sell at this multiple")


def run(store, args):
    outcomes = load_outcomes(store)
    costs = "".join(f"{f'+{c.entry:.0%}/-{c.exit:.0%}':>12}" for c in COST_LEVELS[:3])
    print("Average result per trade, by record of the creator and by entry/exit cost\n")
    print(f"{'creator':<32}{'tokens':>7}{'wins':>7}{'peak':>7}{costs}")
    for name, keep in GROUPS:
        group = [outcome for outcome in outcomes if keep(outcome)]
        if len(group) < MIN_TOKENS:
            print(f"{name:<32}{len(group):>7}  not enough to conclude")
            continue
        wins = sum(outcome["win"] for outcome in group) / len(group)
        peak = statistics.median([o["t_max_s"] for o in group if o["t_max_s"]] or [0])
        results = "".join(
            f"{average_return(group, args.take_profit, level):>+12.0%}" for level in COST_LEVELS[:3]
        )
        print(f"{name:<32}{len(group):>7}{wins:>7.1%}{peak:>6.0f}s{results}")
