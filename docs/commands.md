# Commands

Put `--data FOLDER` right after `pumpwatch` to use another folder than `data`:

```
pumpwatch --data monday run
pumpwatch --data monday report
```

## Recording

| Command | Use |
| --- | --- |
| `pumpwatch run` | records and serves the dashboard |
| `pumpwatch collect` | records without the dashboard, for a server |
| `pumpwatch start` | the same as `run`, in the background: you can close the terminal |
| `pumpwatch status` | tells if it runs in the background, since when, and what it follows |
| `pumpwatch stop` | ends it, and saves everything |
| `pumpwatch dashboard` | shows the dashboard for data already recorded |
| `pumpwatch demo` | shows the dashboard with a recording that comes with pumpwatch |

- `--port 9000` changes the port of the dashboard (`run`, `start`, `dashboard` and `demo`).
- `--watch WALLET` also logs every trade of a wallet (`run`, `start` and `collect`). Repeat it
  to watch several wallets. The Follow buttons of the dashboard do the same.

The dashboard can only be opened from your own computer.

### In the background

`pumpwatch start` is made for collections of several days. It opens no window, and starts
the collection again by itself when it stops after a problem: 5 seconds later, then up to a
minute later if the problem stays. It does not start with the computer.

```
pumpwatch start
pumpwatch status
pumpwatch stop
```

Each `--data` folder has its own: use the same one for the three commands. What happened is
written in `background.log`, next to the data.

The analyses below use every token recorded for at least 15 minutes. Those still
followed after that count with their current price.

## report

What happened to the tokens: price after 15 seconds, 1 minute, 15 minutes, best
price and when, share of wins. It ends with a simulation: buy every token at its
launch, sell at the take profit or at the end.

| Option | Meaning | Default |
| --- | --- | --- |
| `--take-profit` | sell at this multiple of the price | 3 |
| `--entry-cost` | how much more you pay than the price on the screen | 0.30 |
| `--exit-cost` | how much less you get when you sell | 0.35 |
| `--fees` | fees of the buy and of the sale together | 0.04 |

These tokens move so fast that the price on the screen is rarely the one you get.
That is what the costs are for. Lower them if you are fast, for example:

```
pumpwatch report --take-profit 2 --entry-cost 0.10 --exit-cost 0.15
```

## creators

The same simulation for several groups of creators: first launch, two launches or
more, at least half of wins, and so on. Each group is shown with three levels of
costs. `--take-profit` works like above.

## strategies

Tries thousands of rules. A rule is a moment to buy, a price range, a filter such as
"8 buyers or more", a take profit, a stop loss or a trailing stop, and a maximum time.
The best ones are printed, and all of them are saved in `strategies.csv`, ready for a
spreadsheet.

To build your own, with several take profits and more conditions, use the Strategies
page of the dashboard. See [strategies.md](strategies.md).

| Option | Meaning | Default |
| --- | --- | --- |
| `--min-tokens` | ignore the rules that matched fewer tokens | 150 |
| `--top` | number of rules to print | 15 |

With so many tries, some rules look good by chance. To tell them apart, each rule is
also measured on the first and on the second half of the data. A rule worth your
time works on both.

## pings

What the tokens of the dashboard did after they appeared: best price, latest price,
and links given by the creator. `--winners` keeps those that gained 50% or more,
`--losers` those that never went up by 10%.

## wallets

Ranks the wallets by profit, with the usual time between the launch and their first
buy, and how long they hold. A second list keeps those that buy more than 30 seconds
after the launch, slow enough to be followed by hand.

| Option | Meaning | Default |
| --- | --- | --- |
| `--min-tokens` | ignore the wallets that traded fewer tokens | 10 |
| `--top` | number of wallets to print | 15 |

The profit is what the wallet received minus what it spent. Tokens it still holds
count as zero.

## wallet

Reads the latest transactions of one wallet on Solana and sums up how it trades:
size of its buys, price it buys at, time it holds, profit. You do not need to
record anything first.

```
pumpwatch wallet ADDRESS --limit 500
```

`--limit` is the number of transactions to read, 250 by default. The public server
is slow, count about 2 minutes for 250.

## peek

Current price of the tokens launched recently, without waiting for the end of their
tracking. `--min-age` and `--max-age` choose how old they are, in minutes: from 5 to
120 by default.
