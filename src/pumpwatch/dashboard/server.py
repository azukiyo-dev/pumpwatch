"""Serve the dashboard, on this computer only."""

import json
import threading
import time
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import parse_qsl, urlsplit

from pumpwatch.analysis import token
from pumpwatch.analysis.data import NoData
from pumpwatch.dashboard import pages
from pumpwatch.dashboard.board import Board
from pumpwatch.dashboard.worker import Worker

REFRESH_SECONDS = 2
PRICE_SECONDS = 300
LOCAL_NAMES = ("localhost", "127.0.0.1")
MAX_BODY = 1000
KINDS = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
}
# Nothing from another site can run or load in the page
POLICY = "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
POLICY += "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'"


def static_files():
    folder = files("pumpwatch.dashboard").joinpath("static")
    found = {f"/{file.name}": file for file in folder.iterdir()}
    return {**found, "/": folder.joinpath("index.html")}


class Handler(BaseHTTPRequestHandler):
    def __init__(self, board, worker, statics, *args, **kwargs):
        self.board, self.worker, self.statics = board, worker, statics
        super().__init__(*args, **kwargs)

    def do_GET(self):
        if not self.is_local():
            return self.send_error(403)
        parts = urlsplit(self.path)
        if parts.path.startswith("/api/"):
            return self.answer_with(self.read, parts.path[5:], dict(parse_qsl(parts.query)))
        file = self.statics.get(parts.path)
        kind = file and KINDS.get("." + file.name.rpartition(".")[2])
        if not kind:
            return self.send_error(404)
        self.answer(200, file.read_bytes(), kind)

    def do_POST(self):
        """The only thing the page can change is the list of followed wallets."""
        is_json = self.headers.get("Content-Type") == "application/json"
        if not self.is_local() or not is_json or self.path != "/api/follow":
            return self.send_error(403)
        length = int(self.headers.get("Content-Length") or 0)
        self.answer_with(self.follow, self.rfile.read(min(length, MAX_BODY)))

    def is_local(self):
        """Refuse the requests made by other websites open in the browser."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        return host.partition(":")[0] in LOCAL_NAMES and origin in (None, f"http://{host}")

    def read(self, name, options):
        if name == "state":
            return self.board.latest
        folder = str(self.board.store.folder)
        address = options.get("address", "")
        if name == "token":
            return token_page(self.board, address)
        if name == "rule":
            return self.worker.call(pages.try_rule, folder, options)
        if name == "rules":
            return self.worker.call(pages.best_rules, folder, options.get("steady") == "1")
        if name == "wallets":
            minimum, slow = int(options.get("min_tokens", 10)), options.get("slow") == "1"
            return self.worker.call(pages.wallet_list, folder, max(minimum, 2), slow)
        if name == "wallet":
            return self.worker.call(pages.wallet, folder, address)
        if name == "creators":
            minimum = int(options.get("min_tokens", 3))
            return self.worker.call(pages.creator_list, folder, max(minimum, 1))
        if name == "groups":
            return self.worker.call(pages.creator_groups, folder)
        if name == "creator":
            return self.worker.call(pages.creator, folder, address)
        raise NoData("This page does not exist.")

    def follow(self, body):
        wanted = json.loads(body)
        return {"followed": self.board.follow(wanted.get("wallet"), bool(wanted.get("follow")))}

    def answer_with(self, action, *args):
        try:
            code, value = 200, action(*args)
        except NoData as problem:
            code, value = 404, {"error": str(problem)}
        except (ValueError, AttributeError) as problem:
            code, value = 400, {"error": str(problem)}
        self.answer(code, json.dumps(value).encode(), "application/json")

    def answer(self, code, body, kind):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(body)
        except ConnectionError:
            pass  # the page was closed in the meantime

    def log_message(self, *args):
        pass


def token_page(board, mint):
    """Everything about one token, even if the Live page never showed it."""
    store = board.store
    launch = token.find(store, "creations.jsonl", mint)
    if not launch:
        raise NoData("This token is not in what you recorded.")
    row = next((row for row in board.latest["rows"] if row["mint"] == mint), None)
    outcome = board.outcomes.get(mint) or token.find(store, "outcomes.jsonl", mint)
    live = board.live.get(mint, {})
    source = outcome or live
    trades = token.token_trades(store, mint, launch["unix"])
    first_mcap = launch.get("market_cap_sol") or (trades[0][4] if trades else 0)
    path = source.get("path") or [[at, mcap / first_mcap] for at, *_, mcap in trades if first_mcap]
    record = board.load("creators.json", {}).get(launch["creator"], {})
    return {
        "mint": mint,
        "symbol": launch["symbol"],
        "name": launch["name"],
        "creator": launch["creator"],
        "launched": launch["unix"],
        "launch_mcap": first_mcap,
        "status": "done" if outcome else "live" if live or is_tracked(store, mint) else "stopped",
        "row": row,
        "path": path,
        "mult": source.get("final_mult", source.get("mult", path[-1][1] if path else None)),
        "bundle": source.get("bundle_pct", row and row["bundle"]),
        "t_dev_sell": source.get("t_dev_sell"),
        "dev_sold_sol": source.get("dev_sold_sol") or 0,
        "record": {name: record.get(name, 0) for name in ("created", "wins", "migrated", "rugs")},
        "trades": [[at, is_buy, sol] for at, _, is_buy, sol, _ in trades],
        "moments": token.moments(trades, launch["creator"], first_mcap) if first_mcap else [],
        "buyers": token.biggest_buyers(trades, launch["creator"]),
    }


def is_tracked(store, mint):
    """Tell if a token that was never spotted is still followed."""
    try:
        return mint in store.path("tracked.json").read_text(encoding="utf-8")
    except OSError:
        return False


def make_server(store, port):
    board, worker = Board(store), Worker()
    board.refresh()
    board.latest = board.state()
    handler = partial(Handler, board, worker, static_files())
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.worker = worker
    threading.Thread(target=keep_fresh, args=(board,), daemon=True).start()
    print(f"Dashboard: http://localhost:{server.server_port} (Ctrl+C to stop)")
    return server


def keep_fresh(board):
    price_at = None
    while True:
        if price_at is None or time.monotonic() - price_at > PRICE_SECONDS:
            board.refresh_price()
            price_at = time.monotonic()
        try:
            board.refresh()
            board.latest = board.state()
        except Exception as error:
            print(f"Dashboard not refreshed: {type(error).__name__}: {error}")
        time.sleep(REFRESH_SECONDS)


def serve(store, port):
    server = make_server(store, port)
    try:
        server.serve_forever()
    finally:
        server.worker.stop()


def start(store, port):
    """Serve in the background while the collector runs."""
    server = make_server(store, port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
