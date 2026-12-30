"""Everything known about one token while it is being tracked."""

from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone

from pumpwatch import config
from pumpwatch.solana import GRADUATION_MCAP, TOTAL_SUPPLY, curve_progress, decode_address

PATH_STEP = 0.01  # a price point is kept when the price moved by 1% or more
PATH_LIMIT = 2000
WALLET_LIMIT = 5000
FIRST_TRADES = 20


@dataclass
class Token:
    mint: str
    creator: str
    symbol: str | None
    curve: str
    uri: str | None
    created_at: float
    first_mcap: float
    # The creator's record before this launch, so a token never vouches for itself
    creator_prior: int = 0
    creator_winrate: float = 0.0
    candidate: bool = False

    last_mcap: float = 0.0
    max_mcap: float = 0.0
    peak_seconds: float = 0.0
    path: list = field(default_factory=list)  # [seconds since launch, multiple]
    progress: float = 0.0
    migrated: bool = False
    win: bool = False

    buyers: set = field(default_factory=set)
    sellers: set = field(default_factory=set)
    net_sol: dict = field(default_factory=dict)  # wallet -> SOL put in minus SOL taken out
    buys: int = 0
    sells: int = 0
    dust_buys: int = 0
    buy_sol: float = 0.0
    sell_sol: float = 0.0
    bundle_tokens: int = 0
    dev_sold_sol: float = 0.0
    dev_sold_at: float | None = None
    first_trades: list = field(default_factory=list)

    snapshots: dict = field(default_factory=dict)
    ticks: int = 0
    polls: int = 0
    extended: bool = False
    pinged: bool = False
    graduation_done: bool = False
    metadata: dict | None = None
    resumed: bool = False  # the amounts per wallet are lost after a restart

    def __post_init__(self):
        self.last_mcap = self.last_mcap or self.first_mcap
        self.max_mcap = self.max_mcap or self.first_mcap
        self.creator_key = decode_address(self.creator)

    @property
    def mult(self):
        return self.last_mcap / self.first_mcap

    @property
    def max_mult(self):
        return self.max_mcap / self.first_mcap

    @property
    def bundle_share(self):
        return self.bundle_tokens / TOTAL_SUPPLY

    @property
    def dust_share(self):
        return self.dust_buys / max(self.buys, 1)

    @property
    def sol_per_buyer(self):
        return self.buy_sol / max(len(self.buyers), 1)

    @property
    def dev_dumped(self):
        return (
            self.dev_sold_at is not None
            and self.dev_sold_at <= config.DEV_DUMP_SECONDS
            and self.dev_sold_sol > config.DEV_DUMP_SOL
        )

    @property
    def net_holders(self):
        """Wallets that still have money in, which wash trading cannot inflate."""
        return sum(
            net > config.NET_HOLDER_SOL and wallet != self.creator_key
            for wallet, net in self.net_sol.items()
        )

    @property
    def is_real_win(self):
        """Migrated, or doubled thanks to real buyers and not to the creator."""
        return self.migrated or (
            self.max_mult >= config.WIN_MULT
            and len(self.buyers) >= config.WIN_MIN_BUYERS
            and not self.dev_dumped
            and self.bundle_share <= config.MAX_BUNDLE
        )

    @property
    def is_rug(self):
        """Pumped, then fell off a cliff, with signs that it was planned."""
        if self.migrated or self.max_mult < 1.8 or self.mult > 0.5:
            return False
        cliff = any(b[1] / a[1] <= 0.65 for a, b in zip(self.path, self.path[1:]) if a[1] > 0)
        early_buys = sum(side == "b" and at <= 1.0 for at, side, _ in self.first_trades)
        dev_left_early = self.dev_sold_at is not None and self.dev_sold_at <= 120
        return cliff and (early_buys >= 4 or dev_left_early)

    def set_price(self, mcap, now):
        at = round(max(now - self.created_at, 0), 1)
        self.last_mcap = mcap
        last = self.path[-1][1] if self.path else None
        if len(self.path) < PATH_LIMIT and (
            last is None or abs(self.mult - last) >= PATH_STEP * last
        ):
            self.path.append([at, round(self.mult, 4)])
        if mcap > self.max_mcap:
            self.max_mcap = mcap
            self.peak_seconds = at

    def set_progress(self, progress):
        self.progress = max(self.progress, progress)

    def fill_curve(self, virtual_tokens):
        self.set_progress(curve_progress(virtual_tokens))

    def count_trade(self, trade, now):
        at = now - self.created_at
        sol, wallet = trade.sol, trade.wallet
        if len(self.net_sol) < WALLET_LIMIT or wallet in self.net_sol:
            change = sol if trade.is_buy else -sol
            self.net_sol[wallet] = self.net_sol.get(wallet, 0.0) + change
        if trade.is_buy:
            self.buys += 1
            self.buy_sol += sol
            self.dust_buys += sol < config.DUST_SOL
            if len(self.buyers) < WALLET_LIMIT:
                self.buyers.add(wallet)
            if wallet != self.creator_key and at <= config.BUNDLE_SECONDS:
                self.bundle_tokens += trade.tokens
        else:
            self.sells += 1
            self.sell_sol += sol
            if len(self.sellers) < WALLET_LIMIT:
                self.sellers.add(wallet)
            if wallet == self.creator_key:
                self.dev_sold_sol += sol
                if self.dev_sold_at is None:
                    self.dev_sold_at = round(at, 1)
        if len(self.first_trades) < FIRST_TRADES:
            self.first_trades.append([round(at, 2), "b" if trade.is_buy else "s", round(sol, 3)])

    def snapshot(self):
        return {
            "mult": round(self.mult, 4),
            "buyers": len(self.buyers),
            "sellers": len(self.sellers),
            "buy_sol": round(self.buy_sol, 2),
            "sell_sol": round(self.sell_sol, 2),
            "dev_sold": self.dev_sold_at is not None,
            "net_holders": self.net_holders,
        }

    def to_outcome(self, now):
        """The line written in outcomes.jsonl."""
        return {
            "ts": datetime.fromtimestamp(now, timezone.utc).isoformat(),
            "mint": self.mint,
            "creator": self.creator,
            "symbol": self.symbol,
            "candidate": self.candidate,
            "mcap0_sol": self.first_mcap,
            "max_mult": round(self.max_mult, 4),
            "final_mult": round(self.mult, 4),
            "t_max_s": self.peak_seconds,
            "path": self.path,
            "snap": self.snapshots,
            "progress": round(self.progress, 3),
            "progress_peak": round(min(1.0, self.max_mcap / GRADUATION_MCAP), 3),
            "migrated": self.migrated,
            "win": self.win,
            "extended": self.extended,
            "buyers": len(self.buyers),
            "sellers": len(self.sellers),
            "buy_sol": round(self.buy_sol, 2),
            "sell_sol": round(self.sell_sol, 2),
            "net_holders": self.net_holders,
            "n_dust_buys": self.dust_buys,
            "bundle_pct": round(self.bundle_share, 4),
            "dev_sold_sol": round(self.dev_sold_sol, 3),
            "t_dev_sell": self.dev_sold_at,
            "first_trades": self.first_trades,
            "n_ticks": self.ticks,
            "n_polls": self.polls,
            "meta": self.metadata,
        }

    def to_state(self):
        """Data needed to resume tracking after a restart.

        Only the number of wallets is saved: the full lists are heavy, and the
        rules only look at how many there are.
        """
        state = asdict(self)
        del state["net_sol"]
        state["buyers"] = len(self.buyers)
        state["sellers"] = len(self.sellers)
        return state

    @classmethod
    def from_state(cls, state):
        known = {f.name for f in fields(cls)}
        state = {name: value for name, value in state.items() if name in known}
        state["buyers"] = set(range(state["buyers"]))
        state["sellers"] = set(range(state["sellers"]))
        state["snapshots"] = {int(s): value for s, value in state["snapshots"].items()}
        return cls(**{**state, "resumed": True})


def thin(path, limit):
    """Shorten a price path for display, keeping its highest and last points."""
    if len(path) <= limit:
        return path
    step = len(path) // limit + 1
    peak = max(range(len(path)), key=lambda i: path[i][1])
    return [path[i] for i in sorted({*range(0, len(path), step), peak, len(path) - 1})]
