"""What the Strategies, Wallets and Creators pages show.

These functions read a lot of data, so they run in another process: the collector
must never wait for them.
"""

import statistics
import time
from array import array

from pumpwatch import creators as records
from pumpwatch.analysis import backtest, creators, strategies, wallets
from pumpwatch.analysis.data import NoData, load_outcomes, read_trades, trades_between
from pumpwatch.analysis.pings import DEFAULT_AGE
from pumpwatch.analysis.returns import Costs
from pumpwatch.store import Store

KEEP_SECONDS = 60  # before reading the files again
WALLET_HOURS = 24
SHOWN_RULES = 100
SHOWN_ROWS = 300
SHOWN_TRADES = 200
LISTED_TRADES = 12
MAX_GAINS = 10
CREATOR_BARS = 60
CURVE_POINTS = 300

cache = {}


class Path:
    """A price path that takes ten times less memory than a list of lists."""

    def __init__(self, points):
        self.seconds = array("d", (point[0] for point in points))
        self.mults = array("d", (point[1] for point in points))

    def __iter__(self):
        return zip(self.seconds, self.mults)

    def __len__(self):
        return len(self.seconds)


def cached(load):
    """Keep the result of a function for a minute."""

    def wrapper(folder):
        key = (load.__name__, folder)
        if key not in cache or time.monotonic() - cache[key][0] > KEEP_SECONDS:
            cache.pop(key, None)  # frees the memory before loading again
            cache[key] = (time.monotonic(), load(Store(folder)))
        return cache[key][1]

    return wrapper


# Strategies


@cached
def outcomes(store):
    kept = ("mint", "symbol", "creator", "prior", "winrate", "snap", "final_mult", "max_mult")
    kept += ("win", "migrated", "t_max_s", "open", "candidate", "bundle_pct", "t_dev_sell")
    found = []
    for outcome in load_outcomes(store):
        path = Path(outcome.get("path") or ())
        found.append({**{name: outcome.get(name) for name in kept}, "path": path})
    return found


@cached
def spotted(store):
    """Return the age of each token when the Live page showed it."""
    ages = {}
    for name in ("pings.jsonl", "late_pings.jsonl"):
        for ping in store.lines(name):
            age = ping.get("age_s") or DEFAULT_AGE.get(ping["tier"], 30)
            ages[ping["mint"]] = min(age, ages.get(ping["mint"], age))
    return ages


def try_rule(folder, options):
    """Replay one rule, given as the text values of the form."""
    rule = read_rule(options)
    tokens = [outcome for outcome in outcomes(folder) if len(outcome["path"])]
    trades = backtest.try_rule(tokens, rule, spotted(folder))
    result = backtest.sum_up(trades)
    result["recorded"] = len(tokens)
    if trades:
        result["curve"] = shorten(result["curve"], CURVE_POINTS)
        result["trades"] = trades[: -LISTED_TRADES - 1 : -1]
        ranked = sorted(trades, key=lambda trade: -trade["profit"])
        result["best"] = ranked[:LISTED_TRADES]
        result["worst"] = ranked[: -LISTED_TRADES - 1 : -1]
    return result


def read_rule(options):
    def number(name, default=None, low=0.0, high=1e6):
        return check(name, options[name], low, high) if options.get(name) else default

    def seconds(name, default=None, high=7200):
        return int(number(name, default, 1, high)) if options.get(name) else default

    wait = options.get("wait", "")
    if wait not in backtest.WAITS:
        raise ValueError(f"wait must be one of {', '.join(filter(None, backtest.WAITS))}")
    flags = ("first_launch", "creator_holds", "no_spam", "break_even", "creator_sells")
    return backtest.Rule(
        start=None
        if options.get("start") == "spotted"
        else int(number("start", 30, high=backtest.LAST_PURCHASE)),
        wait=wait,
        move=number("move", 0.3, low=0.01, high=0.99 if wait == "dip" else 100),
        within=seconds("within", 300),
        price_from=number("price_from", 0.0),
        price_to=number("price_to", float("inf")),
        min_buyers=int(number("min_buyers", 0)),
        min_holders=int(number("min_holders", 0)),
        min_bought=number("min_bought", 0.0),
        min_ratio=number("min_ratio", 0.0),
        max_bundle=number("max_bundle", high=1),
        min_winrate=number("min_winrate", 0.0, high=1),
        gains=read_gains(options.get("gains", "")),
        stop_loss=number("stop_loss", low=0.01, high=0.99),
        trailing=number("trailing", low=0.01, high=0.99),
        trailing_from=number("trailing_from", 0.0),
        hold=seconds("hold"),
        slow_after=seconds("slow_after"),
        slow_gain=number("slow_gain", 1.0),
        costs=Costs(number("entry_cost", 0.10, high=5), number("exit_cost", 0.15, high=0.99), 0.04),
        **{name: options.get(name) == "1" for name in flags},
    )


def read_gains(text):
    """Read "2:0.5,3:stake": sell half at x2, then enough at x3 to get the stake back."""
    parts = [part.partition(":") for part in text.split(",") if part]
    if len(parts) > MAX_GAINS:
        raise ValueError(f"gains must have {MAX_GAINS} parts at most")
    return tuple(
        backtest.Gain(
            check("gains", price, 1.01, 1e6),
            None if share == "stake" else check("gains", share, 0.01, 1),
        )
        for price, _, share in parts
    )


def check(name, text, low, high):
    value = float(text)
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low:g} and {high:g}")
    return value


@cached
def every_rule(store):
    tokens = [outcome for outcome in outcomes(str(store.folder)) if len(outcome["path"])]
    smallest = 150 if len(tokens) >= 1500 else max(20, len(tokens) // 10)
    return strategies.evaluate(tokens, smallest), len(tokens), smallest


def best_rules(folder, steady):
    """Return the best rules at a realistic cost, or only those good on both halves."""
    rules, tokens, smallest = every_rule(folder)
    shown = [rule for rule in rules if rule["entry_cost"] >= strategies.REALISTIC_ENTRY]
    if steady:
        shown = [rule for rule in shown if rule["first_half"] > 0 and rule["second_half"] > 0]
    prices = {name: (low, high) for name, low, high in strategies.PRICES}
    return {
        "tried": len(rules),
        "tokens": tokens,
        "min_tokens": smallest,
        "rules": [
            {
                **rule,
                "price_from": prices[rule["price"]][0],
                "price_to": None if rule["price"] == "above 3" else prices[rule["price"]][1],
            }
            for rule in shown[:SHOWN_RULES]
        ],
    }


# Wallets


@cached
def positions(store):
    launches = {r["mint"]: (r["unix"], r["symbol"]) for r in store.lines("creations.jsonl")}
    end = time.time()
    if not next(trades_between(store, end - WALLET_HOURS * 3600, end), None):
        end = last_trade(store)
    trades = read_trades(trades_between(store, end - WALLET_HOURS * 3600, end))
    found = wallets.read_positions(trades)
    if not found:
        raise NoData("No trade recorded yet.")
    return found, launches


def last_trade(store):
    """Return the time of the last launch, close enough to the last trade."""
    return max((r["unix"] for r in store.lines("creations.jsonl")), default=0) + 3600


def wallet_list(folder, min_tokens, slow):
    found, launches = positions(folder)
    times = {mint: unix for mint, (unix, _) in launches.items()}
    active = wallets.summarize(found, times, min_tokens)
    shown = [w for w in active if w.delay > wallets.SLOW_SECONDS] if slow else active
    return {
        "wallets": len(found),
        "active": len(active),
        "winners": sum(wallet.profit > 0 for wallet in active),
        "shown": len(shown),
        "rows": [
            {
                "address": wallet.address,
                "tokens": wallet.tokens,
                "profit": round(wallet.profit, 3),
                "spent": round(wallet.spent, 2),
                "delay": round(wallet.delay, 1),
                "hold": None if wallet.hold is None else round(wallet.hold, 1),
                "winning": wallet.winning,
            }
            for wallet in shown[:SHOWN_ROWS]
        ],
    }


def wallet(folder, address):
    found, launches = positions(folder)
    if address not in found:
        raise NoData("This wallet made no trade in what you recorded.")
    rows = []
    for mint, position in found[address].items():
        launched, symbol = launches.get(mint, (None, None))
        bought, sold = position.bought_at, position.sold_at
        rows.append(
            {
                "mint": mint,
                "symbol": symbol,
                "at": bought or sold,
                "spent": round(position.spent, 3),
                "received": round(position.received, 3),
                "delay": round(bought - launched, 1) if bought and launched else None,
                "hold": round(sold - bought, 1) if bought and sold else None,
            }
        )
    rows.sort(key=lambda row: row["at"])
    total, curve = 0.0, []
    for row in rows:
        total += row["received"] - row["spent"]
        curve.append(round(total, 3))
    closed = [row for row in rows if row["received"] and row["spent"]]
    delays = [row["delay"] for row in rows if row["delay"] is not None]
    holds = [row["hold"] for row in closed if row["hold"] is not None]
    return {
        "address": address,
        "tokens": len(rows),
        "profit": round(total, 3),
        "spent": round(sum(row["spent"] for row in rows), 2),
        "winning": sum(r["received"] > r["spent"] for r in closed) / len(closed)
        if closed
        else None,
        "delay": statistics.median(delays) if delays else None,
        "hold": statistics.median(holds) if holds else None,
        "curve": shorten(curve, CURVE_POINTS),
        "rows": rows[: -SHOWN_TRADES - 1 : -1],
    }


# Creators


@cached
def results(store):
    """Return the result of each token, by address."""
    try:
        return {o["mint"]: o for o in outcomes(str(store.folder))}
    except NoData:
        return {}


def creator_list(folder, min_tokens):
    known = records.Creators(Store(folder).load("creators.json", {}))
    if not len(known):
        raise NoData("No creator recorded yet.")
    done, rows = results(folder), []
    for address in known.records:
        record = known.get(address)
        if record["created"] < min_tokens:
            continue
        rows.append(
            {
                **describe(address, record, done),
                "bars": [
                    [round(done[mint]["max_mult"], 2), done[mint]["win"]]
                    for mint in record["tokens"][-CREATOR_BARS:]
                    if mint in done
                ],
            }
        )
    rows.sort(key=lambda row: (-row["wins"], -row["winrate"], row["launches"]))
    return {"creators": len(known), "shown": len(rows), "rows": rows[:SHOWN_ROWS]}


def creator_groups(folder):
    """Compare the tokens of creators with different track records."""
    found = []
    for name, keep in creators.GROUPS:
        group = [outcome for outcome in outcomes(folder) if keep(outcome)]
        if len(group) >= creators.MIN_TOKENS:
            found.append(
                {
                    "name": name,
                    "tokens": len(group),
                    "wins": sum(bool(outcome["win"]) for outcome in group) / len(group),
                    "best": statistics.median(outcome["max_mult"] for outcome in group),
                }
            )
    return {"groups": found}


def creator(folder, address):
    store = Store(folder)
    known = records.Creators(store.load("creators.json", {}))
    if address not in known.records:
        raise NoData("This wallet launched no token in what you recorded.")
    record, done = known.get(address), results(folder)
    mints = set(record["tokens"])
    rows = []
    for launch in store.lines("creations.jsonl"):
        if launch["mint"] in mints:
            outcome = done.get(launch["mint"])
            rows.append(
                {
                    "mint": launch["mint"],
                    "symbol": launch["symbol"],
                    "at": launch["unix"],
                    "first_buy": launch.get("initial_buy_sol"),
                    "best": outcome and outcome["max_mult"],
                    "final": outcome and outcome["final_mult"],
                    "peak_s": outcome and outcome["t_max_s"],
                    "win": outcome and outcome["win"],
                    "migrated": outcome and outcome["migrated"],
                    "open": outcome and outcome["open"],
                }
            )
    return {**describe(address, record, done), "rows": rows[::-1]}


def describe(address, record, done):
    """Sum up a creator. Tokens still moving after 15 minutes count in the win rate."""
    still_open = sum(mint in done and bool(done[mint]["open"]) for mint in record["tokens"])
    judged = max(record["finalized"] + still_open, record["wins"])
    return {
        "address": address,
        "launches": record["created"],
        "judged": judged,
        "wins": record["wins"],
        "winrate": record["wins"] / judged if judged else 0.0,
        "migrated": record["migrated"],
        "rugs": record["rugs"],
    }


def shorten(values, limit):
    if len(values) <= limit:
        return values
    step = len(values) / (limit - 1)
    return [values[int(i * step)] for i in range(limit - 1)] + [values[-1]]
