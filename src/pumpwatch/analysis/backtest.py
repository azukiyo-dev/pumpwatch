"""Replay one strategy on the recorded prices, for the Strategies page.

Prices are multiples: of the launch price when buying, of the buying price when
selling. A gain is sold at its exact level. Everything else is sold at the first
price seen after the signal, because these tokens often fall in a single trade.
"""

import statistics
from bisect import bisect_right
from dataclasses import dataclass

from pumpwatch import config
from pumpwatch.analysis.data import creator_holds, snapshot
from pumpwatch.analysis.returns import Costs

# Most tokens are followed for 15 minutes: a later purchase would have no future
LAST_PURCHASE = 600
WAITS = ("", "ready", "rise", "dip", "rebound")

# Results are grouped by size, from a total loss to more than double
RESULT_LEVELS = (-0.75, -0.5, -0.25, 0, 0.25, 0.5, 1)


@dataclass(frozen=True)
class Gain:
    """Sell a part when the price reaches this multiple of the buying price."""

    price: float
    share: float | None = 1.0  # of what was bought, None to get back the money put in


@dataclass(frozen=True)
class Rule:
    # When to buy
    start: int | None = 30  # seconds after the launch, None for the moment it is spotted
    wait: str = ""  # buy at once, or wait for a move or for the conditions
    move: float = 0.3
    within: int = 300  # seconds, then give up

    # Conditions, checked with what is known when buying
    price_from: float = 0.0
    price_to: float = float("inf")
    min_buyers: int = 0
    min_holders: int = 0
    min_bought: float = 0.0  # SOL
    min_ratio: float = 0.0  # SOL bought for each SOL sold
    max_bundle: float | None = None  # share of the supply bought at the launch by others
    min_winrate: float = 0.0  # of a creator with 2 launches or more
    first_launch: bool = False
    creator_holds: bool = False
    no_spam: bool = False

    # When to sell
    gains: tuple[Gain, ...] = ()
    break_even: bool = False  # after the first gain, stop at the buying price
    stop_loss: float | None = None
    trailing: float | None = None  # sell after this fall from the top
    trailing_from: float = 0.0  # price that turns the trailing stop on
    hold: int | None = None
    slow_after: int | None = None  # sell after this time if the price is below slow_gain
    slow_gain: float = 1.0
    creator_sells: bool = False

    costs: Costs = Costs(0.10, 0.15)

    @property
    def kept(self):
        """What remains of 1 SOL bought and sold at the same price."""
        return (1 - self.costs.exit) * (1 - self.costs.fees) / (1 + self.costs.entry)


def try_rule(outcomes, rule, spotted=None):
    """Return the trades made by one rule, oldest launch first.

    spotted gives the age of each token when it was shown on the dashboard. Buying
    earlier than that would be cheating: nobody knew yet.
    """
    trades = []
    for outcome in outcomes:
        start = rule.start if rule.start is not None else (spotted or {}).get(outcome["mint"])
        found = start is not None and find_purchase(outcome, start, rule)
        if not found:
            continue
        bought_at, price = found
        sales = sell(outcome, bought_at, price, rule)
        received = sum(sale["share"] * sale["price"] for sale in sales) * rule.kept
        trades.append(
            {
                "mint": outcome["mint"],
                "symbol": outcome.get("symbol"),
                "bought_at": bought_at,
                "price": price,
                "profit": round(received - 1, 4),
                "sales": [{**sale, "share": round(sale["share"], 4)} for sale in sales],
            }
        )
    return trades


# Buying


def find_purchase(outcome, start, rule):
    """Return (seconds, price) of the first moment the rule buys, or None."""
    first = top = low = None
    for at, price in moments(outcome, start, rule):
        if first is None:
            first = top = low = price
        top, low = max(top, price), min(low, price)
        moved = {
            "rise": price >= first * (1 + rule.move),
            "dip": price <= top * (1 - rule.move),
            "rebound": price >= low * (1 + rule.move),
        }
        if price and moved.get(rule.wait, True) and accepts(rule, outcome, at, price):
            return at, price
    return None


def moments(outcome, start, rule):
    """Yield (seconds, price) each time something new is known, in order."""
    price, later = 1.0, {}
    for seconds, mult in outcome["path"]:
        if seconds <= start:
            price = mult
        elif not rule.wait:
            break
        else:
            later[seconds] = mult  # the last price of this moment
    yield start, price
    if not rule.wait:
        return
    end = start + rule.within
    if start <= LAST_PURCHASE:
        end = min(end, LAST_PURCHASE)
    for seconds in sorted({*later, *config.SNAPSHOT_SECONDS}):
        if start < seconds <= end:
            price = later.get(seconds, price)
            yield seconds, price


def accepts(rule, outcome, at, price):
    """Tell if the token passes all the conditions at this moment."""
    if not rule.price_from <= price < rule.price_to:
        return False
    if rule.first_launch and outcome["prior"]:
        return False
    if rule.min_winrate and (outcome["prior"] < 2 or outcome["winrate"] < rule.min_winrate):
        return False
    if rule.no_spam and not outcome["candidate"]:
        return False
    if rule.creator_holds and not creator_holds(outcome, at):
        return False
    if rule.max_bundle is not None and (
        at < config.BUNDLE_SECONDS or outcome["bundle_pct"] > rule.max_bundle
    ):
        return False
    known = bisect_right(config.SNAPSHOT_SECONDS, at)
    snap = snapshot(outcome, config.SNAPSHOT_SECONDS[known - 1]) if known else {}
    bought, sold = snap.get("buy_sol", 0), snap.get("sell_sol", 0)
    return (
        snap.get("buyers", 0) >= rule.min_buyers
        and snap.get("net_holders", 0) >= rule.min_holders
        and bought >= rule.min_bought
        and (not rule.min_ratio or (bool(snap) and bought >= rule.min_ratio * sold))
    )


# Selling


def sell(outcome, bought_at, bought_price, rule):
    """Return every sale: reason, share of what was bought, price and seconds held."""
    sales, left = [], 1.0
    top = last = 1.0
    gains = sorted(rule.gains, key=lambda gain: gain.price)
    reached = 0
    signals = timed_signals(outcome, bought_at, rule)

    def sale(reason, share, price, held):
        nonlocal left
        share = min(share, left)
        left = left - share if left - share > 1e-6 else 0.0
        held = held if held is None else round(held, 1)
        sales.append({"reason": reason, "share": share, "price": price, "held": held})

    def follow_signals(until):
        """Sell for the reasons that depend on time, up to this moment."""
        while left and signals and signals[0][0] < until:
            held, reason, below = signals.pop(0)
            if last < below:
                sale(reason, left, last, held)

    for seconds, mult in outcome["path"]:
        held = seconds - bought_at
        if held <= 0:
            continue
        follow_signals(held)
        if not left:
            return sales
        last = mult / bought_price
        level, reason = highest_stop(rule, top, reached)
        if last <= level:
            sale(reason, left, last, held)
            return sales
        while reached < len(gains) and last >= gains[reached].price and left:
            gain = gains[reached]
            reached += 1
            share = 1 / (gain.price * rule.kept) if gain.share is None else gain.share
            sale(f"gain {reached}", share, gain.price, held)
        if not left:
            return sales
        top = max(top, last)
    follow_signals(float("inf"))
    if left:
        sale("end", left, outcome["final_mult"] / bought_price, None)
    return sales


def timed_signals(outcome, bought_at, rule):
    """Return (seconds held, reason, sell only below this price) in order."""
    always = float("inf")
    signals = []
    if rule.hold:
        signals.append((rule.hold, "time", always))
    if rule.slow_after:
        signals.append((rule.slow_after, "too slow", rule.slow_gain))
    creator_sold = outcome.get("t_dev_sell")
    if rule.creator_sells and creator_sold is not None and creator_sold > bought_at:
        signals.append((creator_sold - bought_at, "creator sold", always))
    return sorted(signals)


def highest_stop(rule, top, reached):
    """Return the price that sells everything, and which of the stops it is."""
    level, reason = rule.stop_loss or -1.0, "stop loss"
    if rule.trailing and top >= rule.trailing_from and top * (1 - rule.trailing) > level:
        level, reason = top * (1 - rule.trailing), "trailing stop"
    if rule.break_even and reached and level < 1:
        level, reason = 1.0, "break even"
    return level, reason


# Results


def sum_up(trades):
    """Describe the result of a rule: average, regularity and spread."""
    profits = [trade["profit"] for trade in trades]
    if not profits:
        return {"tokens": 0}
    half = len(profits) // 2
    total, curve = 0.0, []
    for profit in profits:
        total += profit
        curve.append(round(total, 3))
    levels = [0] * (len(RESULT_LEVELS) + 1)
    for profit in profits:
        levels[sum(profit >= level for level in RESULT_LEVELS)] += 1
    won = [profit for profit in profits if profit > 0]
    lost = [profit for profit in profits if profit <= 0]
    return {
        "tokens": len(profits),
        "average": statistics.fmean(profits),
        "median": statistics.median(profits),
        "winning": len(won) / len(profits),
        "average_win": statistics.fmean(won) if won else None,
        "average_loss": statistics.fmean(lost) if lost else None,
        "first_half": statistics.fmean(profits[:half]) if half else None,
        "second_half": statistics.fmean(profits[half:]),
        "curve": curve,
        "levels": levels,
        "reasons": sum_up_reasons(trades),
    }


def sum_up_reasons(trades):
    """Tell how much was sold for each reason, and at which price on average."""
    found = {}
    for trade in trades:
        for sale in trade["sales"]:
            one = found.setdefault(sale["reason"], [0, 0.0, 0.0])
            one[0] += 1
            one[1] += sale["share"]
            one[2] += sale["share"] * sale["price"]
    return [
        {"reason": reason, "trades": count, "sold": sold / len(trades), "price": value / sold}
        for reason, (count, sold, value) in found.items()
    ]
