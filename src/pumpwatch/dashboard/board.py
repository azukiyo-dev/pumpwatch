"""Gather what the Live page shows from the files of the collector."""

import json
import threading
import time
import urllib.request

from pumpwatch import config
from pumpwatch.analysis.pings import DEFAULT_AGE, after_ping
from pumpwatch.collector import FOLLOWED
from pumpwatch.solana import decode_address
from pumpwatch.tokens import thin

KEPT_PINGS = 500
SHOWN_TOKENS = 200
LANE_POINTS = 160
SHOWN_EVENTS = 20
SILENCE_SECONDS = 20  # without news for that long, the collector is stopped
SOL_PRICES = (
    ("https://api.binance.com/api/v3/ticker/price?symbol=SOLUSDT", lambda data: data["price"]),
    (
        "https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd",
        lambda data: data["solana"]["usd"],
    ),
)


class Tail:
    """Read only the lines added to a file since the last time."""

    def __init__(self, path):
        self.path = path
        self.position = 0

    def read(self):
        try:
            with open(self.path, "rb") as file:
                if file.seek(0, 2) < self.position:
                    self.position = 0  # the file was replaced
                file.seek(self.position)
                block = file.read()
        except OSError:
            return []
        complete = block[: block.rfind(b"\n") + 1]
        self.position += len(complete)
        return [json.loads(line) for line in complete.splitlines() if is_json(line)]


def is_json(line):
    try:
        json.loads(line)
    except ValueError:
        return False
    return True


class Board:
    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self.ping_files = [Tail(store.path(n)) for n in ("pings.jsonl", "late_pings.jsonl")]
        self.outcome_file = Tail(store.path("outcomes.jsonl"))
        self.watched_file = Tail(store.path("watched_trades.jsonl"))
        self.pings = []
        self.outcomes = {}
        self.events = []
        self.live = {}
        self.sol_usd = None

    def refresh(self):
        """Take in what the collector wrote since the last call."""
        with self.lock:
            for file in self.ping_files:
                self.pings += file.read()
            self.pings = sorted(self.pings, key=lambda ping: ping["unix"])[-KEPT_PINGS:]
            pinged = {ping["mint"] for ping in self.pings}
            for outcome in self.outcome_file.read():
                if outcome["mint"] in pinged:
                    self.outcomes[outcome["mint"]] = outcome
            self.live = self.load("live.json", self.live)
            self.events = (self.events + self.watched_file.read())[-SHOWN_EVENTS:]

    def load(self, name, default):
        try:
            return self.store.load(name, default)
        except OSError:
            return default

    def refresh_price(self):
        for url, read in SOL_PRICES:
            try:
                with urllib.request.urlopen(url, timeout=10) as response:
                    self.sol_usd = float(read(json.load(response)))
                    return
            except (OSError, ValueError, KeyError):
                continue

    def state(self):
        """Return everything the page needs."""
        with self.lock:
            tokens = {}
            for ping in self.pings:
                tokens.setdefault(ping["mint"], []).append(ping)
            rows = [self.row(mint, pings) for mint, pings in tokens.items()]
        rows.sort(key=lambda row: -row["pings"][-1]["unix"])
        status = self.load("status.json", None)
        now = time.time()
        settled = [row["pings"][0] for row in rows if row["mult"] is not None and is_old(row, now)]
        return {
            "now": now,
            "status": status,
            "recording": bool(status) and now - status["unix"] < SILENCE_SECONDS,
            "sol_usd": self.sol_usd,
            "rows": rows[:SHOWN_TOKENS],
            "settled": len(settled),
            "went_up": sum(ping["best"] >= 1.5 for ping in settled),
            "followed": self.followed(),
            "events": self.events[::-1],
        }

    def row(self, mint, pings):
        first, last = pings[0], pings[-1]
        outcome, live = self.outcomes.get(mint), self.live.get(mint)
        source = outcome or live or {}
        path = source.get("path", [])
        mult = source.get("final_mult", source.get("mult"))
        row = {
            "mint": mint,
            "symbol": first["symbol"],
            "creator": first["creator"],
            "status": "done" if outcome else "live" if live else "stopped",
            "launched": round(first["unix"] - age(first), 1),
            "launch_mcap": first["mcap_sol"] / first["mult_at_ping"],
            "pings": [describe(ping, path, mult) for ping in pings],
            "path": thin(path, LANE_POINTS),
            "mult": mult,
            "peak_s": source.get("t_max_s", source.get("peak_s")),
            "buyers": source.get("buyers", last["buyers"]),
            "holding": source.get("net_holders"),
            "bundle": first["bundle_pct"],
            "dev_sold_sol": source.get("dev_sold_sol") or 0,
            "t_dev_sell": source.get("t_dev_sell"),
            "creator_prior": first["creator_prior"],
            "creator_winrate": first["creator_winrate"],
            "creator_rugs": last["creator_rugs"],
            "migrated": source.get("migrated", False),
            "links": links(source.get("meta")),
        }
        if row["holding"] is None:
            row["holding"] = last["net_holders"]
        row["warnings"] = warnings(row)
        return row

    # Followed wallets

    def followed(self):
        return self.load(FOLLOWED, [])

    def follow(self, wallet, wanted):
        """Add or remove a wallet. The collector reads this list all the time."""
        if not isinstance(wallet, str) or not decode_address(wallet):
            raise ValueError("This is not a Solana address.")
        with self.lock:
            wallets = [other for other in self.followed() if other != wallet]
            self.store.save(FOLLOWED, [*wallets, wallet] if wanted else wallets)
        return self.followed()


def is_old(row, now):
    """Tell if the token had enough time to show what it can do.

    Tokens that go up are tracked for longer, so waiting for the end would hide them.
    """
    return row["status"] == "done" or now - row["pings"][0]["unix"] > config.TRACK_MINUTES * 60


def age(ping):
    return ping.get("age_s") or DEFAULT_AGE.get(ping["tier"], 30)


def describe(ping, path, mult):
    best, now = after_ping(ping, path, mult) if mult is not None else (None, None)
    return {
        "tier": ping["tier"],
        "unix": ping["unix"],
        "at": age(ping),
        "mult": ping["mult_at_ping"],
        "mcap": ping["mcap_sol"],
        "best": best,
        "now": now,
    }


def links(found):
    """Keep only real web links: they are written by whoever launched the token."""
    found = found or {}
    kept = {name: str(found.get(name) or "") for name in ("website", "twitter", "telegram")}
    return {n: url for n, url in kept.items() if url.startswith(("https://", "http://"))}


def warnings(row):
    """Say in a few words what looks wrong with a token."""
    found = []
    if row["dev_sold_sol"] > 1:
        found.append("creator sold")
    if row["creator_rugs"]:
        found.append("creator did a rug")
    if row["bundle"] > 0.2:
        found.append(f"{row['bundle']:.0%} bought at launch")
    if row["holding"] is not None and row["holding"] < 10:
        found.append("few holders")
    return found
