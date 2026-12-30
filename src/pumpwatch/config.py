"""Endpoints and thresholds. Change the thresholds here to try other rules."""

import os

# Where the data comes from. A private RPC is more stable than the public one.
LAUNCH_FEED = "wss://pumpportal.fun/api/data"
RPC_HTTP = os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
RPC_WS = os.environ.get("SOLANA_RPC_WS", "wss://api.mainnet-beta.solana.com")

# Descriptions are stored on IPFS, where any gateway gives the same files.
# ipfs.io, the one most creators use, now refuses programs.
IPFS_GATEWAY = "https://ipfs.filebase.io/ipfs/"

DASHBOARD_PORT = 8787

# Address of a Discord webhook, to receive the spotted tokens in a channel
DISCORD_WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL")

# Tracking
TRACK_MINUTES = 15
EXTENDED_MINUTES = 120  # for tokens that are still alive after TRACK_MINUTES
EXTEND_IF_PROGRESS = 0.25
EXTEND_IF_MULT = 3.0
MAX_TRACKED = 5000
SNAPSHOT_SECONDS = (15, 30, 60, 180, 300, 900)
POLL_SECONDS = 60
TICK_SECONDS = 2
SAVE_SECONDS = 30
STATUS_SECONDS = 60

# Trades
DUST_SOL = 0.01  # a smaller buy is noise used to inflate the buyer count
BUNDLE_SECONDS = 1.5  # buys this close to the launch were prepared in advance
NET_HOLDER_SOL = 0.05  # a wallet still holds if it put in this much more than it took out

# A win: the token migrated, or doubled thanks to real buyers
WIN_MULT = 2.0
WIN_MIN_BUYERS = 15
DEV_DUMP_SOL = 3.0
DEV_DUMP_SECONDS = 60

# Creators who launch many tokens that almost never win
SPAM_MIN_TOKENS = 4
SPAM_MAX_WINRATE = 0.20

# Red flags shared by all pings
MIN_SOL_PER_BUYER = 0.05
MAX_DUST_SHARE = 0.30
MAX_BUNDLE = 0.30

# Early ping, 30 seconds after the launch
EARLY_SECONDS = 30
EARLY_MIN_BUYERS = 15
EARLY_MIN_MULT = 1.15
EARLY_MAX_MULT = 6.0
METADATA_MIN_BUYERS = 5

# Late ping, 3 minutes after the launch
LATE_SECONDS = 180
LATE_MIN_BUYERS = 45
LATE_MAX_SELL_RATIO = 0.75
LATE_MIN_NET_HOLDERS = 25

# Graduation ping, when the bonding curve starts to fill up
GRAD_PROGRESS = 0.35
GRAD_MIN_BUYERS = 20
GRAD_MIN_BUY_RATIO = 0.52
GRAD_MAX_TOP_HOLDER = 0.06
GRAD_MAX_TOP10 = 0.35
