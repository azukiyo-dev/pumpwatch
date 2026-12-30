"""Track record of every wallet that launched a token."""

from pumpwatch import config

EMPTY = {"created": 0, "tokens": [], "finalized": 0, "wins": 0, "migrated": 0, "rugs": 0}
KEPT_TOKENS = 200


class Creators:
    def __init__(self, records=None):
        self.records = records or {}

    def __len__(self):
        return len(self.records)

    def get(self, wallet):
        return {**EMPTY, **self.records.get(wallet, {})}

    def reputation(self, wallet):
        """Return (launches, win rate).

        A win counts as soon as it happens, a loss only once tracking ends.
        """
        record = self.get(wallet)
        judged = max(record["finalized"], record["wins"])
        return record["created"], record["wins"] / judged if judged else 0.0

    def is_spammer(self, wallet):
        record = self.get(wallet)
        if record["created"] < config.SPAM_MIN_TOKENS:
            return False
        return record["wins"] / record["created"] < config.SPAM_MAX_WINRATE

    def is_rugger(self, wallet):
        """True when at least half of the wins were in fact pump and dumps."""
        record = self.get(wallet)
        return record["rugs"] >= 1 and record["rugs"] >= record["wins"] - record["rugs"]

    def add_launch(self, wallet, mint):
        record = self.get(wallet)
        record["created"] += 1
        record["tokens"] = [*record["tokens"], mint][-KEPT_TOKENS:]
        self.records[wallet] = record

    def add(self, wallet, field):
        if wallet in self.records:
            self.records[wallet] = self.get(wallet)
            self.records[wallet][field] += 1
