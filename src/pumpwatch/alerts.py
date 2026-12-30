"""Send the spotted tokens and the watched wallets to a Discord channel."""

import asyncio
import logging

import aiohttp

from pumpwatch import config

log = logging.getLogger("pumpwatch")

MOMENTS = {"early": "30 seconds after its launch", "late180": "3 minutes after its launch"}
VERBS = {"buy": "bought", "sell": "sold", "launch": "launched"}
SPECIAL = set("\\*_`~|>[]()<#:@")


def plain(text):
    """Names are chosen by strangers: show them as they are, without formatting."""
    text = " ".join(str(text or "?").split())[:40]
    return "".join(f"\\{char}" if char in SPECIAL else char for char in text)


def about_ping(ping):
    moment = MOMENTS.get(ping["tier"], "while its curve fills up")
    return (
        f"**{plain(ping['symbol'])}** spotted {moment}: {ping['buyers']} buyers, "
        f"{ping['net_holders']} still holding, {ping['mcap_sol']:.0f} SOL\n<{ping['url']}>"
    )


def about_wallet(event):
    amount = "" if event["sol"] is None else f"{event['sol']:.2f} SOL of "
    return (
        f"{event['wallet'][:4]}...{event['wallet'][-4:]} {VERBS[event['side']]} {amount}"
        f"**{plain(event['symbol'] or event['mint'][:8])}**\n<https://pump.fun/coin/{event['mint']}>"
    )


async def send_all(queue, session):
    while True:
        text = await queue.get()
        try:
            status = await send(session, text)
            problem = None if status < 300 else f"HTTP {status}"
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
            problem = type(error).__name__
        if problem:
            # The error itself is not printed, it can contain the secret address
            log.warning("[discord] message not sent (%s)", problem)
        await asyncio.sleep(0.5)


async def send(session, text):
    body = {"content": text, "allowed_mentions": {"parse": []}}
    timeout = aiohttp.ClientTimeout(total=10)
    for _ in range(3):
        async with session.post(config.DISCORD_WEBHOOK, json=body, timeout=timeout) as response:
            if response.status != 429:
                break
            wait = float((await response.json()).get("retry_after", 1))
        await asyncio.sleep(min(wait, 30))
    return response.status
