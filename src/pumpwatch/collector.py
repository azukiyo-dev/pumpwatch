"""Listen to pump.fun, track every new token and write what happens to it.

This only observes: no wallet, no private key, no order.
"""

import asyncio
import inspect
import json
import logging
import time
from collections import deque
from contextlib import suppress
from datetime import datetime, timezone

import aiohttp
import websockets

from pumpwatch import alerts, config, metadata, signals, solana
from pumpwatch.creators import Creators
from pumpwatch.tokens import Token, thin

log = logging.getLogger("pumpwatch")

FOLLOWED = "followed.json"  # wallets chosen on the dashboard
LIVE_POINTS = 400
REPLAY_SECONDS = 6
SEEN_LIMIT = 50_000
RPC_BATCH = 100
MAX_DELAY = 2.0  # change connection when the trades are this late, in seconds
CATCH_UP_SECONDS = 6
ACCOUNT_OPTIONS = {"encoding": "base64", "commitment": "confirmed"}


class Collector:
    def __init__(self, store, watched=(), clock=time.time):
        self.store = store
        self.clock = clock
        self.given = {solana.decode_address(wallet): wallet for wallet in watched}
        self.watched = dict(self.given)
        self.followed_at = None
        self.note = None  # shown on the dashboard
        self.creators = Creators(store.load("creators.json", {}))
        self.tokens = {}
        self.by_key = {}  # 32-byte mint -> token
        self.pools = {}  # PumpSwap pool -> token, once migrated

        # Bundled buys arrive just before the launch itself is announced, so
        # recent trades are kept and replayed when a new token shows up.
        self.recent = deque(maxlen=3000)

        # The RPC often sends the same transaction several times
        self.seen = {}

        self.to_describe = asyncio.Queue()
        self.to_graduate = asyncio.Queue()
        self.to_follow = asyncio.Queue()
        self.to_announce = asyncio.Queue()

        self.trade_socket = None
        self.background = set()
        self.behind = 0.0  # how late the latest trade was received, in seconds
        self.clock_gap = None
        self.last_trade_at = 0.0
        self.said = set()
        self.trade_file = None
        self.trade_count = 0
        self.status_count = 0
        self.last_save = self.last_status = clock()

    # Launches

    def on_launch_event(self, event):
        if event.get("txType") == "create":
            self.on_create(event)
        elif event.get("txType") == "migrate" and event.get("mint") in self.tokens:
            self.on_migration(self.tokens[event["mint"]])

    def on_create(self, event):
        mint, creator = event.get("mint"), event.get("traderPublicKey")
        if not mint or not creator:
            return
        now = self.clock()
        prior, winrate = self.creators.reputation(creator)
        record = {
            "ts": datetime.fromtimestamp(now, timezone.utc).isoformat(),
            "unix": int(now),
            "mint": mint,
            "creator": creator,
            "name": event.get("name"),
            "symbol": event.get("symbol"),
            "initial_buy_sol": event.get("solAmount"),
            "market_cap_sol": event.get("marketCapSol"),
            "creator_prior_tokens": prior,
            "creator_winrate": round(winrate, 3),
        }
        self.store.append("creations.jsonl", {**record, "raw": event})
        self.creators.add_launch(creator, mint)

        candidate = not self.creators.is_spammer(creator)
        if candidate:
            self.store.append("candidates.jsonl", record)
        if solana.decode_address(creator) in self.watched:
            self.write_watched("launch", creator, mint, record["symbol"], now)
        self.track(event, prior, winrate, candidate, now)

    def track(self, event, prior, winrate, candidate, now):
        key = solana.decode_address(event["mint"])
        complete = event.get("marketCapSol") and event.get("bondingCurveKey") and key
        if not complete or event.get("pool") != "pump" or len(self.tokens) >= config.MAX_TRACKED:
            return
        token = Token(
            mint=event["mint"],
            creator=event["traderPublicKey"],
            symbol=event.get("symbol"),
            curve=event["bondingCurveKey"],
            uri=event.get("uri"),
            created_at=now,
            first_mcap=event["marketCapSol"],
            creator_prior=prior,
            creator_winrate=winrate,
            candidate=candidate,
        )
        self.add(token)
        for at, trade in self.recent:
            if trade.mint == key and now - at < REPLAY_SECONDS:
                self.on_token_trade(token, trade, at)

    def add(self, token):
        self.tokens[token.mint] = token
        self.by_key[solana.decode_address(token.mint)] = token

    def forget(self, token):
        del self.tokens[token.mint]
        del self.by_key[solana.decode_address(token.mint)]
        self.pools = {pool: other for pool, other in self.pools.items() if other is not token}

    def on_migration(self, token):
        if token.migrated:
            return
        token.migrated = True
        log.info("[migration] %s x%.1f at best", token.symbol, token.max_mult)
        self.check_win(token)
        self.to_follow.put_nowait(token)

    # Trades

    def on_logs(self, value):
        """Handle the logs of one transaction."""
        if value.get("err") is not None or self.is_repeat(value.get("signature")):
            return
        for event in solana.read_events(value.get("logs")):
            if trade := solana.decode_trade(event):
                self.on_trade(trade)
            elif self.pools and (swap := solana.decode_swap(event)):
                self.on_swap(*swap)

    def is_repeat(self, signature):
        if signature in self.seen:
            return True
        if signature:
            self.seen[signature] = True
            if len(self.seen) > SEEN_LIMIT:
                del self.seen[next(iter(self.seen))]
        return False

    def on_trade(self, trade):
        at = self.trade_time(trade)
        self.write_trade(trade, at)
        self.recent.append((at, trade))
        if token := self.by_key.get(trade.mint):
            self.on_token_trade(token, trade, at)

    def trade_time(self, trade):
        """When the trade really happened, on the clock of this computer.

        The server can be several seconds late, but the blockchain gives the second
        of each trade. The smallest gap seen lately tells how far both clocks are
        apart, without the delay.
        """
        now = self.clock()
        gap = now - trade.time
        if self.clock_gap is None:
            self.clock_gap = gap
        drift = 0.01 * (now - self.last_trade_at)
        self.clock_gap = min(self.clock_gap + drift, gap)
        self.last_trade_at = now
        at = min(now, trade.time + self.clock_gap + 0.5)
        self.behind = now - at
        return at

    def on_token_trade(self, token, trade, at):
        self.trade_count += 1
        token.ticks += 1
        token.set_price(trade.mcap, at)
        self.check_win(token)
        token.fill_curve(trade.virtual_tokens)
        self.check_graduation(token)
        token.count_trade(trade, at)

    def on_swap(self, pool, mcap):
        if token := self.pools.get(pool):
            token.ticks += 1
            token.set_price(mcap, self.clock())

    def write_trade(self, trade, now):
        mint = solana.encode_address(trade.mint)
        wallet = solana.encode_address(trade.wallet)
        if self.trade_file is None:
            self.trade_file = open(self.store.path("trades.jsonl"), "a", encoding="utf-8")
        self.trade_file.write(
            f'[{now:.1f},"{mint}","{wallet}",{int(trade.is_buy)},{trade.sol:.4f},{trade.mcap:.2f}]\n'
        )
        if trade.wallet in self.watched:
            token = self.by_key.get(trade.mint)
            side = "buy" if trade.is_buy else "sell"
            self.write_watched(
                side, wallet, mint, token and token.symbol, now, trade.sol, round(trade.mcap, 2)
            )

    def write_watched(self, side, wallet, mint, symbol, now, sol=None, mcap=None):
        """Log what a watched wallet did: a buy, a sale or a launch."""
        record = {
            "unix": round(now, 1),
            "wallet": wallet,
            "mint": mint,
            "symbol": symbol,
            "side": side,
            "sol": sol,
            "mcap_sol": mcap,
        }
        self.store.append("watched_trades.jsonl", record)
        amount = "" if sol is None else f" {sol:.2f} SOL of"
        log.info("[watched] %s %s%s %s", wallet[:6], side, amount, symbol or mint[:8])
        self.announce(alerts.about_wallet(record))

    def read_followed(self):
        """Watch the wallets chosen on the dashboard, as soon as the list changes."""
        try:
            changed = self.store.path(FOLLOWED).stat().st_mtime_ns
        except OSError:
            return
        if changed != self.followed_at:
            self.followed_at = changed
            chosen = self.store.load(FOLLOWED, [])
            self.watched = {**self.given, **{solana.decode_address(w): w for w in chosen}}

    # Rules

    def check_win(self, token):
        if not token.win and token.is_real_win:
            token.win = True
            self.creators.add(token.creator, "wins")
            log.info("[win] %s x%.1f", token.symbol, token.max_mult)

    def check_snapshot(self, token, seconds, now):
        snapshot = token.snapshots[seconds] = token.snapshot()
        if seconds == config.EARLY_SECONDS:
            if snapshot["buyers"] >= config.METADATA_MIN_BUYERS and token.uri:
                self.to_describe.put_nowait(token)
            if signals.is_early(snapshot):
                self.ping(token, "early", "pings.jsonl", now)
        elif seconds == config.LATE_SECONDS and signals.is_late(snapshot):
            self.ping(token, "late180", "late_pings.jsonl", now)

    def ping(self, token, tier, name, now):
        if reason := signals.red_flag(token, self.creators):
            log.info("[reject] %s (%s): %s", token.symbol, tier, reason)
            return
        record = signals.make_ping(token, self.creators, tier, now)
        token.pinged = True
        self.store.append(name, record)
        log.info(
            "[ping] %s (%s) x%.2f, %d buyers, %d still holding, %s",
            token.symbol,
            tier,
            token.mult,
            record["buyers"],
            record["net_holders"],
            record["url"],
        )
        self.announce(alerts.about_ping(record))

    def announce(self, text):
        if config.DISCORD_WEBHOOK:
            self.to_announce.put_nowait(text)

    def check_graduation(self, token):
        if token.graduation_done or token.migrated or token.progress < config.GRAD_PROGRESS:
            return
        if reason := signals.graduation_flag(token, self.creators):
            token.graduation_done = True
            log.info("[reject] %s (grad): %s", token.symbol, reason)
        elif signals.is_graduating(token):
            token.graduation_done = True
            self.to_graduate.put_nowait(token)

    # Regular work

    def tick(self):
        now = self.clock()
        for token in list(self.tokens.values()):
            self.check_win(token)
            age = now - token.created_at
            for seconds in config.SNAPSHOT_SECONDS:
                if age >= seconds and seconds not in token.snapshots:
                    self.check_snapshot(token, seconds, now)
            if age >= config.TRACK_MINUTES * 60 and not token.extended:
                token.extended = (
                    token.progress >= config.EXTEND_IF_PROGRESS
                    or token.mult >= config.EXTEND_IF_MULT
                )
                if not token.extended:
                    self.finish(token, now)
            elif age >= config.EXTENDED_MINUTES * 60:
                self.finish(token, now)

        self.flush_trades()
        self.save_live()
        self.save_status(now)
        if now - self.last_save > config.SAVE_SECONDS:
            self.save()
            self.last_save = now
        if now - self.last_status > config.STATUS_SECONDS:
            log.info(
                "[status] %d tokens tracked, %.0f trades/s on them, %d creators known, %.0fs late",
                len(self.tokens),
                self.trade_rate(now),
                len(self.creators),
                self.behind,
            )
            self.last_status, self.status_count = now, self.trade_count
        self.read_followed()

    def finish(self, token, now):
        """Stop tracking a token and write its result."""
        self.forget(token)
        self.creators.add(token.creator, "finalized")
        if token.migrated:
            self.creators.add(token.creator, "migrated")
        if token.is_rug:
            self.creators.add(token.creator, "rugs")
        self.store.append("outcomes.jsonl", token.to_outcome(now))

    def save(self):
        self.store.save("creators.json", self.creators.records, indent=1)
        self.store.save("tracked.json", [token.to_state() for token in self.tokens.values()])
        self.flush_trades()

    def flush_trades(self):
        if self.trade_file:
            self.trade_file.flush()

    def save_live(self):
        """Give the dashboard the price of the pinged tokens still being tracked."""
        live = {
            token.mint: {
                "path": thin(token.path, LIVE_POINTS),
                "mult": round(token.mult, 4),
                "peak_s": token.peak_seconds,
                "buyers": len(token.buyers),
                "net_holders": None if token.resumed else token.net_holders,
                "dev_sold_sol": round(token.dev_sold_sol, 3),
                "t_dev_sell": token.dev_sold_at,
                "migrated": token.migrated,
                "meta": token.metadata,
            }
            for token in self.tokens.values()
            if token.pinged
        }
        try:
            self.store.save("live.json", live)
        except OSError:
            pass  # on Windows the file may be open in the dashboard, next time will do

    def save_status(self, now):
        """Tell the dashboard that the collector is alive."""
        status = {
            "unix": round(now, 1),
            "tokens": len(self.tokens),
            "trades_per_s": round(self.trade_rate(now), 1),
            "late_s": round(self.behind, 1),
            "note": self.note,
        }
        with suppress(OSError):
            self.store.save("status.json", status)

    def trade_rate(self, now):
        return (self.trade_count - self.status_count) / max(now - self.last_status, 1)

    def restore(self):
        for state in self.store.load("tracked.json", []):
            token = Token.from_state(state)
            self.add(token)
            if token.migrated:
                self.to_follow.put_nowait(token)
        if self.tokens:
            log.info("Tracking resumed for %d tokens", len(self.tokens))

    # Network

    async def run(self):
        self.restore()
        async with aiohttp.ClientSession() as http, metadata.new_session() as web:
            self.http = http
            try:
                await asyncio.gather(
                    self.stay_connected("launches", self.listen_to_launches),
                    self.stay_connected("trades", self.listen_to_trades),
                    self.keep_doing(config.TICK_SECONDS, self.tick),
                    self.keep_doing(config.POLL_SECONDS, self.read_curves),
                    self.work(self.to_describe, lambda token: self.describe(web, token), 0.8),
                    self.work(self.to_graduate, self.check_holders, 0.5),
                    self.work(self.to_follow, self.find_pool, 0),
                    alerts.send_all(self.to_announce, http),
                )
            finally:
                self.save()
                if self.trade_file:
                    self.trade_file.close()

    async def stay_connected(self, name, listen):
        delay = 1
        while True:
            started = time.monotonic()
            reason = "closed by the server"
            try:
                await listen()
            except Exception as error:
                reason = f"{type(error).__name__}: {error}"
            if time.monotonic() - started > 5:
                delay = 1
                await asyncio.sleep(0.2)
            else:
                log.warning("[%s] cannot connect (%s), next try in %ds", name, reason, delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)

    def say_once(self, text):
        if text not in self.said:
            self.said.add(text)
            log.info(text)

    async def keep_doing(self, seconds, action):
        while True:
            started = time.monotonic()
            try:
                result = action()
                if inspect.isawaitable(result):
                    await result
            except Exception:
                log.exception("Error ignored, the collection goes on")
            await asyncio.sleep(max(1, seconds - (time.monotonic() - started)))

    async def work(self, queue, action, pause):
        while True:
            token = await queue.get()
            try:
                await action(token)
            except Exception as error:
                log.warning("%s: %s: %s", token.symbol, type(error).__name__, error)
            await asyncio.sleep(pause)

    async def listen_to_launches(self):
        async with websockets.connect(config.LAUNCH_FEED, max_size=2**22) as socket:
            for method in ("subscribeNewToken", "subscribeMigration"):
                await socket.send(json.dumps({"method": method}))
            self.say_once("Connected to the launch feed")
            async for message in socket:
                event = json.loads(message)
                if isinstance(event, dict):
                    self.on_launch_event(event)

    async def listen_to_trades(self):
        """Read the trades, and return when the server is too late.

        The public RPC gets later and later on a connection, until it closes it. So
        the next connection is opened before that, while this one is still read for
        a moment. Trades received twice are skipped.
        """
        started = time.monotonic()
        socket = await websockets.connect(config.RPC_WS, max_size=2**23)
        self.trade_socket = socket
        for address in (solana.FEE_CONFIG, *map(solana.encode_address, self.pools)):
            await self.subscribe(address)
        self.say_once("Connected to the trade feed")
        while self.behind <= MAX_DELAY or time.monotonic() - started <= CATCH_UP_SECONDS:
            self.on_message(await socket.recv())
        task = asyncio.create_task(self.catch_up(socket))
        self.background.add(task)
        task.add_done_callback(self.background.discard)

    async def catch_up(self, socket):
        async def read():
            while True:
                self.on_message(await socket.recv())

        with suppress(asyncio.TimeoutError, websockets.ConnectionClosed):
            await asyncio.wait_for(read(), CATCH_UP_SECONDS)
        await socket.close()

    def on_message(self, message):
        event = json.loads(message)
        if event.get("method") == "logsNotification":
            self.on_logs(event["params"]["result"]["value"])

    async def subscribe(self, address):
        params = [{"mentions": [address]}, {"commitment": "confirmed"}]
        await self.trade_socket.send(json.dumps(solana.rpc_body("logsSubscribe", params)))

    async def rpc(self, method, params):
        timeout = aiohttp.ClientTimeout(total=20)
        body = solana.rpc_body(method, params)
        async with self.http.post(config.RPC_HTTP, json=body, timeout=timeout) as response:
            response.raise_for_status()
            return (await response.json()).get("result")

    async def read_curves(self):
        """Read the curves on chain, in case the trade feed missed something."""
        tokens = [token for token in self.tokens.values() if not token.migrated]
        for start in range(0, len(tokens), RPC_BATCH):
            batch = tokens[start : start + RPC_BATCH]
            params = [[token.curve for token in batch], ACCOUNT_OPTIONS]
            try:
                accounts = (await self.rpc("getMultipleAccounts", params))["value"]
            except Exception as error:
                log.warning("[rpc] %s: %s, next try later", type(error).__name__, error)
                return
            for token, account in zip(batch, accounts):
                curve = account and solana.decode_curve(account["data"][0])
                if curve and token.mint in self.tokens:
                    self.on_curve(token, curve)
            await asyncio.sleep(0.4)

    def on_curve(self, token, curve):
        if not curve.in_sol:
            self.forget(token)
            return
        token.polls += 1
        token.set_price(curve.mcap, self.clock())
        self.check_win(token)
        token.set_progress(curve.progress)
        if curve.complete:
            self.on_migration(token)
        self.check_graduation(token)

    async def describe(self, session, token):
        token.metadata = await metadata.fetch(session, token.uri)

    async def check_holders(self, token):
        try:
            result = await self.rpc("getTokenLargestAccounts", [token.mint])
        except aiohttp.ClientResponseError as error:
            self.say_once(
                f"No graduation ping: this RPC refuses to list the holders ({error.status}). "
                "Set SOLANA_RPC_URL to your own RPC to get them."
            )
            return
        amounts = [float(account.get("uiAmount") or 0) for account in result["value"]]
        if reason := signals.holders_flag(amounts):
            log.info("[reject] %s (grad): %s", token.symbol, reason)
        elif amounts:
            self.ping(token, "grad", "pings.jsonl", self.clock())

    async def find_pool(self, token):
        """Find the PumpSwap pool of a migrated token, to keep following its price."""
        memcmp = {"offset": solana.POOL_MINT_OFFSET, "bytes": token.mint}
        params = [solana.PUMPSWAP_PROGRAM, {**ACCOUNT_OPTIONS, "filters": [{"memcmp": memcmp}]}]
        for _ in range(5):
            if pools := await self.rpc("getProgramAccounts", params):
                address = pools[0]["pubkey"]
                self.pools[solana.decode_address(address)] = token
                if self.trade_socket:
                    # If the feed is being cut, the next connection asks for this pool
                    with suppress(websockets.ConnectionClosed):
                        await self.subscribe(address)
                return
            await asyncio.sleep(8)  # the pool can appear a few seconds after the migration
        log.info("%s: pool not found", token.symbol)
