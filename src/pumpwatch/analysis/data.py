"""Load the collected files in the shape the analyses need."""

import json

from pumpwatch.tokens import Token

ORDER_MARGIN = 30  # trades are written in the order they arrive, a few seconds off


class NoData(Exception):
    """Raised with a message for the user when a file is missing or empty."""


def load_outcomes(store):
    """Return every token tracked for 15 minutes, from the oldest to the newest launch.

    Those that still move are tracked for longer. They count too, with their price of
    now: leaving them out would only show the tokens that went nowhere.
    """
    known = {
        record["mint"]: (record["unix"], record["creator_prior_tokens"], record["creator_winrate"])
        for record in store.lines("creations.jsonl")
    }
    outcomes = {outcome["mint"]: outcome for outcome in still_tracked(store)}
    outcomes.update((outcome["mint"], outcome) for outcome in store.lines("outcomes.jsonl"))
    if not outcomes:
        raise NoData(
            f"No result in {store.folder} yet. Run the collector first: "
            "a token is tracked for 15 minutes before its result counts."
        )
    for mint, outcome in outcomes.items():
        launched, outcome["prior"], outcome["winrate"] = known.get(mint, (0, 0, 0.0))
        outcome["launched"] = launched
    return sorted(outcomes.values(), key=lambda outcome: outcome["launched"])


def still_tracked(store):
    """Yield the result so far of the tokens tracked for more than 15 minutes."""
    for state in store.load("tracked.json", []):
        if state["extended"]:
            outcome = Token.from_state(state).to_outcome(0)
            snapshots = {str(seconds): value for seconds, value in outcome["snap"].items()}
            yield {**outcome, "snap": snapshots, "open": True}


def trades_between(store, start, end):
    """Yield the lines of trades.jsonl in this period, without reading the whole file."""
    try:
        file = open(store.path("trades.jsonl"), "rb")
    except FileNotFoundError:
        return
    with file:
        low, high = 0, file.seek(0, 2)
        while high - low > 65_536:
            middle = (low + high) // 2
            file.seek(middle)
            file.readline()  # probably cut
            if trade_time(file.readline()) < start - ORDER_MARGIN:
                low = middle
            else:
                high = middle
        file.seek(low)
        if low:
            file.readline()
        for line in file:
            at = trade_time(line)
            if at > end + ORDER_MARGIN:
                return
            if start <= at <= end and line.endswith(b"\n"):
                yield line


def trade_time(line):
    try:
        return float(line[1 : line.index(b",")])
    except ValueError:
        return 0.0 if line else float("inf")


def read_trades(lines):
    for line in lines:
        try:
            yield json.loads(line)
        except ValueError:
            continue


def snapshot(outcome, seconds):
    """Return the snapshot taken at this moment, or an empty one."""
    return outcome.get("snap", {}).get(str(seconds), {})


def creator_holds(outcome, seconds):
    """Tell if the creator had sold nothing yet at this moment."""
    sold_at = outcome.get("t_dev_sell")
    return sold_at is None or sold_at > seconds


def percentile(sorted_values, share):
    return sorted_values[min(int(len(sorted_values) * share), len(sorted_values) - 1)]
