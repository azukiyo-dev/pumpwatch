"""The rules that turn a token into a ping.

A ping means "this one is worth a look", at three moments: 30 seconds after the
launch, 3 minutes after, and when the bonding curve starts to fill up.
"""

from datetime import datetime, timezone

from pumpwatch import config


def creator_flag(token, creators):
    if creators.is_rugger(token.creator):
        return "creator has already pulled the rug"
    if creators.is_spammer(token.creator):
        return "creator launches tokens in series"
    return None


def red_flag(token, creators):
    """Return the reason to ignore a token, or None."""
    if token.sol_per_buyer < config.MIN_SOL_PER_BUYER or token.dust_share > config.MAX_DUST_SHARE:
        return "fake buyers"
    if token.bundle_share > config.MAX_BUNDLE:
        return f"{token.bundle_share:.0%} of the supply bought at the launch"
    return creator_flag(token, creators)


def is_early(snapshot):
    return (
        not snapshot["dev_sold"]
        and snapshot["buyers"] >= config.EARLY_MIN_BUYERS
        and config.EARLY_MIN_MULT <= snapshot["mult"] < config.EARLY_MAX_MULT
    )


def is_late(snapshot):
    sell_ratio = snapshot["sellers"] / max(snapshot["buyers"], 1)
    return (
        snapshot["buyers"] >= config.LATE_MIN_BUYERS
        and sell_ratio < config.LATE_MAX_SELL_RATIO
        and snapshot["net_holders"] >= config.LATE_MIN_NET_HOLDERS
    )


def graduation_flag(token, creators):
    """Return the reason to ignore for good a token whose curve is filling up."""
    if token.dev_dumped:
        return f"creator sold {token.dev_sold_sol:.1f} SOL after {token.dev_sold_at:.0f}s"
    if token.bundle_share > config.MAX_BUNDLE:
        return f"{token.bundle_share:.0%} of the supply bought at the launch"
    if token.dust_share > config.MAX_DUST_SHARE:
        return "fake buyers"
    return creator_flag(token, creators)


def is_graduating(token):
    """True once enough real buyers are there. Can become true later on."""
    trades = token.buys + token.sells
    volume = token.buy_sol + token.sell_sol
    return (
        len(token.buyers) >= config.GRAD_MIN_BUYERS
        and token.buys >= config.GRAD_MIN_BUY_RATIO * trades
        and token.buy_sol >= config.GRAD_MIN_BUY_RATIO * volume
        and token.sol_per_buyer >= config.MIN_SOL_PER_BUYER
    )


def holders_flag(amounts):
    """Check the largest accounts of a token. The biggest one is the curve itself."""
    shares = sorted((amount / 1e9 for amount in amounts), reverse=True)[1:]
    top, top10 = max(shares, default=0.0), sum(shares[:10])
    if top > config.GRAD_MAX_TOP_HOLDER or top10 > config.GRAD_MAX_TOP10:
        return f"few holders own most of it (top 1: {top:.1%}, top 10: {top10:.1%})"
    return None


def make_ping(token, creators, tier, now):
    return {
        "ts": datetime.fromtimestamp(now, timezone.utc).isoformat(),
        "unix": round(now, 1),
        "tier": tier,
        "mint": token.mint,
        "curve": token.curve,
        "symbol": token.symbol,
        "age_s": round(now - token.created_at, 1),
        "mult_at_ping": round(token.mult, 4),
        "mcap_sol": round(token.last_mcap, 1),
        "progress": round(token.progress, 3),
        "buyers": len(token.buyers),
        "sellers": len(token.sellers),
        "buy_sol": round(token.buy_sol, 2),
        "sell_sol": round(token.sell_sol, 2),
        "sol_per_buyer": round(token.sol_per_buyer, 3),
        "dust_share": round(token.dust_share, 3),
        "bundle_pct": round(token.bundle_share, 4),
        "net_holders": token.net_holders,
        "creator": token.creator,
        "creator_prior": token.creator_prior,
        "creator_winrate": round(token.creator_winrate, 2),
        "creator_rugs": creators.get(token.creator)["rugs"],
        "url": f"https://pump.fun/coin/{token.mint}",
    }
