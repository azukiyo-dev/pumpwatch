"""What the pinged tokens did after the ping."""

import statistics

from pumpwatch.analysis.data import NoData, load_outcomes

DEFAULT_AGE = {"early": 30, "late180": 180}


def add_arguments(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--winners", action="store_true", help="only those that gained 50%% or more")
    group.add_argument("--losers", action="store_true", help="only those that never went up 10%%")


def after_ping(ping, path, final):
    """Return (best price, final price) compared to the price at the ping."""
    entry = ping["mult_at_ping"]
    age = ping.get("age_s") or DEFAULT_AGE.get(ping["tier"], 30)
    best = max([mult for at, mult in path if at > age] + [final])
    return best / entry, final / entry


def run(store, args):
    pings = [*store.lines("pings.jsonl"), *store.lines("late_pings.jsonl")]
    if not pings:
        raise NoData(f"No ping in {store.folder} yet.")
    outcomes = {outcome["mint"]: outcome for outcome in load_outcomes(store)}
    rows = []
    for ping in pings:
        if outcome := outcomes.get(ping["mint"]):
            best, final = after_ping(ping, outcome["path"], outcome["final_mult"])
            rows.append((best, final, ping, outcome))
    if not rows:
        raise NoData(f"{len(pings)} pings, but none of these tokens is 15 minutes old yet.")

    for tier in dict.fromkeys(row[2]["tier"] for row in rows):
        group = [row for row in rows if row[2]["tier"] == tier]
        best = [row[0] for row in group]
        final = [row[1] for row in group]
        up = sum(value >= 1.5 for value in best)
        print(
            f"{tier}: {len(group)} pings, best x{statistics.median(best):.2f}, "
            f"final x{statistics.median(final):.2f} (medians), "
            f"{up} gained 50% or more ({up / len(group):.0%})"
        )

    if args.winners:
        rows = [row for row in rows if row[0] >= 1.5]
    elif args.losers:
        rows = [row for row in rows if row[0] < 1.1]
    print(f"\n{'token':<14}{'tier':<9}{'at ping':>8}{'best':>8}{'final':>8}{'buyers':>8}  links")
    for best, final, ping, outcome in sorted(rows, key=lambda row: -row[0]):
        print(
            f"{str(ping['symbol'])[:12]:<14}{ping['tier']:<9}x{ping['mult_at_ping']:>6.2f} "
            f"x{best:>6.2f} x{final:>6.2f}{ping['buyers']:>8}  {links(outcome)}"
        )


def links(outcome):
    found = outcome.get("meta") or {}
    return ", ".join(name for name in ("twitter", "telegram", "website") if found.get(name)) or "-"
