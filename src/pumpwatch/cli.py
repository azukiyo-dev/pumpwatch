"""Command line: pumpwatch <command>."""

import argparse
import asyncio
import logging
import sys
import tempfile

from pumpwatch import __version__, config, solana
from pumpwatch.analysis import creators, peek, pings, report, strategies, wallet, wallets
from pumpwatch.analysis.data import NoData
from pumpwatch.collector import Collector
from pumpwatch.dashboard import server
from pumpwatch.demo import Demo
from pumpwatch.store import Store

ANALYSES = {
    "report": (report, "what happened to the tokens, and the result of buying them all"),
    "creators": (creators, "does the record of the creator help?"),
    "strategies": (strategies, "try thousands of buying and selling rules"),
    "pings": (pings, "what the pinged tokens did after the ping"),
    "wallets": (wallets, "which wallets make money, and how fast they buy"),
    "wallet": (wallet, "study one wallet from its history on Solana"),
    "peek": (peek, "current price of the tokens launched recently"),
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="pumpwatch",
        description="Watch pump.fun live, record every launch and test buying rules.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--data", default="data", metavar="FOLDER", help="default: %(default)s")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    for name, text in (
        ("run", "collect and open the dashboard, the usual way to start"),
        ("collect", "collect without the dashboard"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument(
            "--watch",
            action="append",
            default=[],
            metavar="WALLET",
            type=address,
            help="also log every trade of this wallet, can be repeated",
        )
    command = commands.add_parser("dashboard", help="only show data already collected")
    commands.add_parser("demo", help="try the dashboard with a real recording, nothing is kept")
    for name in ("run", "dashboard", "demo"):
        commands.choices[name].add_argument("--port", type=int, default=config.DASHBOARD_PORT)

    for name, (module, text) in ANALYSES.items():
        module.add_arguments(commands.add_parser(name, help=text, description=module.__doc__))
    return parser


def address(text):
    if solana.decode_address(text) is None:
        raise argparse.ArgumentTypeError(f"{text} is not a valid Solana address")
    return text


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    store = Store(args.data)

    if args.command in ANALYSES:
        try:
            ANALYSES[args.command][0].run(store, args)
        except NoData as problem:
            print(problem, file=sys.stderr)
            return 1
        return 0

    try:
        if args.command == "demo":
            return run_demo(args.port)
        store.folder.mkdir(parents=True, exist_ok=True)
        if args.command == "dashboard":
            server.serve(store, args.port)
        else:
            set_up_logs(store)
            if args.command == "run":
                server.start(store, args.port)
            asyncio.run(Collector(store, args.watch).run())
    except KeyboardInterrupt:
        print("Stopped." if args.command == "demo" else "Stopped, everything is saved.")
    except OSError as problem:
        print(problem, file=sys.stderr)
        return 1
    return 0


def run_demo(port):
    prefix = "pumpwatch-demo-"
    with tempfile.TemporaryDirectory(prefix=prefix, ignore_cleanup_errors=True) as folder:
        store = Store(folder)
        print("Preparing the demo, a few seconds...")
        demo = Demo(store)
        try:
            demo.catch_up()
            dashboard = server.start(store, port)
            try:
                asyncio.run(demo.run())
            finally:
                dashboard.worker.stop()
        finally:
            demo.close()


def set_up_logs(store):
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(store.path("collector.log"), encoding="utf-8"),
        ],
    )
