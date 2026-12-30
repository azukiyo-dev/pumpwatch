"""Read the current price of recent tokens on Solana, without waiting for results."""

import time

from pumpwatch import solana
from pumpwatch.analysis.data import NoData, percentile

BATCH = 100


def add_arguments(parser):
    parser.add_argument("--min-age", type=float, default=5, help="in minutes")
    parser.add_argument("--max-age", type=float, default=120, help="in minutes")


def run(store, args):
    now = time.time()
    launches = {}
    for record in store.lines("creations.jsonl"):
        age = (now - record["unix"]) / 60
        curve = record["raw"].get("bondingCurveKey")
        if args.min_age <= age <= args.max_age and curve and record["market_cap_sol"]:
            launches[curve] = record
    if not launches:
        raise NoData(
            f"No token launched between {args.min_age:g} and {args.max_age:g} minutes ago."
        )

    curves = list(launches)
    found = []
    for start in range(0, len(curves), BATCH):
        batch = curves[start : start + BATCH]
        accounts = solana.rpc("getMultipleAccounts", [batch, {"encoding": "base64"}])["value"]
        for address, account in zip(batch, accounts):
            curve = account and solana.decode_curve(account["data"][0])
            if curve and curve.in_sol:
                record = launches[address]
                found.append((curve.mcap / record["market_cap_sol"], record, curve.complete))
        time.sleep(0.5)
    if not found:
        raise NoData("None of these tokens could be read on Solana.")

    mults = sorted(mult for mult, _, _ in found)
    print(f"{len(found)} tokens, {sum(complete for *_, complete in found)} migrated")
    print(f"  median price: x{percentile(mults, 0.5):.2f} of the launch price")
    for level in (1.5, 2, 5):
        above = sum(mult >= level for mult in mults)
        print(f"  x{level:g} or more: {above} ({above / len(mults):.1%})")
    print("\nHighest right now")
    for mult, record, complete in sorted(found, key=lambda row: -row[0])[:5]:
        age = (now - record["unix"]) / 60
        print(f"  x{mult:<8.2f}{record['symbol']!s:<14}{age:>4.0f} min{'  migrated' * complete}")
