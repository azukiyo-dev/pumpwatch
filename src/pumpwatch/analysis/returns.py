"""Replay a buy on the recorded price of a token, with realistic costs."""

import statistics
from typing import NamedTuple


class Costs(NamedTuple):
    entry: float = 0.30  # bought this much above the launch price
    exit: float = 0.35  # sold this much below the displayed price
    fees: float = 0.04  # both ways


def exit_multiple(outcome, take_profit, stop_loss, entry_cost):
    """Return the sale price divided by the purchase price, before exit costs.

    The take profit is filled at its exact level, which is optimistic. The stop
    loss is filled at the first price seen below it, because these tokens often
    lose most of their value in a single trade.
    """
    entry = 1 + entry_cost
    for _, mult in outcome.get("path") or ():
        if mult >= entry * take_profit:
            return take_profit
        if stop_loss and mult <= entry * stop_loss:
            return mult / entry
    if outcome["max_mult"] >= entry * take_profit:
        return take_profit
    return outcome["final_mult"] / entry


def returns(outcomes, take_profit, costs, stop_loss=None):
    """Return the net result of each trade: 0.1 is +10%, -1 is a total loss."""
    kept = (1 - costs.exit) * (1 - costs.fees)
    return [
        exit_multiple(outcome, take_profit, stop_loss, costs.entry) * kept - 1
        for outcome in outcomes
    ]


def average_return(outcomes, take_profit, costs, stop_loss=None):
    results = returns(outcomes, take_profit, costs, stop_loss)
    return statistics.mean(results) if results else 0.0
