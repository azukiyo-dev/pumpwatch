<h1>
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/images/banner-light.svg">
    <img src="docs/images/banner-dark.svg" width="100%" alt="pumpwatch: every pump.fun launch, live, on one time scale">
  </picture>
</h1>

Hundreds of tokens are launched on [pump.fun](https://pump.fun) every hour. pumpwatch
records all of them, shows you the ones worth a look, and lets you test your ideas on
what really happened.

It runs on your computer and it is free. No account, no API key, no wallet: it only
watches, and never buys or sells anything.

## Try it now

You need Python 3.10 or newer.

```
git clone https://github.com/azukiyo-dev/pumpwatch
cd pumpwatch
pip install .
pumpwatch demo
```

Open http://localhost:8787. The demo replays 90 minutes of the real market, so every
page is already full. Then switch to the live market:

```
pumpwatch run
```

To collect for days without a window, use `pumpwatch start` and `pumpwatch stop`. It starts
again by itself after a problem.

The first tokens show up within a few minutes. Stop with Ctrl+C: next time, pumpwatch
picks up where it was.

## See the market at a glance

Each token is a lane, and all the lanes share the same time scale. The white ring is
the moment pumpwatch spotted the token. The orange mark is its creator selling.

![The Live page: one lane per token, with its price since the launch](docs/images/live.png)

Star the ones you like, hide the risky ones, and turn the alerts on to hear about the
next one, in your browser or on Discord.

## Build your strategy

Pick when to buy, on which conditions, and how to sell. The result on real prices
shows up right away, slippage and fees included.

![The pieces of a strategy: when to buy, on which conditions, and how to sell](docs/images/builder.png)

- **Buy** after a set time, when the token is spotted, on a dip, on a rebound, or as
  soon as your conditions are met.
- **Only if** it has enough buyers, more SOL coming in than going out, a creator with a
  good record who has not sold, and more.
- **Sell** with several take profits, your stake first and the rest later, a stop loss, a
  trailing stop, a break-even stop, a time limit, or when the creator sells.

![The Strategies page: the pieces of a strategy on the left, its result on the right](docs/images/strategies.png)

Add a piece, change a number, keep the versions you like and compare them. Everything is
explained in [strategies.md](docs/strategies.md).

## Then dig deeper

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/token.png" alt="Price chart of a token, with the moments it was spotted and its creator sold">
      <h3>Open a token</h3>
      Its price, every buy and sale, the biggest buyers, and what its creator launched
      before.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/trade.png" alt="Price chart of a token, with B where the strategy bought and S where it sold">
      <h3>Check every trade</h3>
      Click a token to see where your strategy bought (B) and sold (S), and what
      happened next.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/wallets.png" alt="Wallets ranked by profit, with a bar from their first buy to their last sale">
      <h3>Follow the best wallets</h3>
      Who makes money, how fast they buy, how long they hold. Follow one, and its next
      trades appear on the dashboard.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/creators.png" alt="Creators with one bar per token they launched">
      <h3>Know the creators</h3>
      One bar per token they launched, in pink when it won. Spot the serial launchers in
      a second.
    </td>
  </tr>
</table>

## How it works

<p>
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/images/steps-light.svg">
    <img src="docs/images/steps-dark.svg" width="100%" alt="At the launch, pumpwatch looks up what the creator did before. After 30 seconds and after 3 minutes, it checks the token and shows it on the dashboard if it passes. After 15 minutes the result is written down, or after 2 hours for the tokens that still move.">
  </picture>
</p>

Two free sources are enough. [PumpPortal](https://pumpportal.fun) announces the
launches, and the logs of the pump.fun program on Solana give every trade with its
exact price.

You can change every threshold in [config.py](src/pumpwatch/config.py). To know more:

- [Strategies](docs/strategies.md): every way to buy and sell, and how the prices are chosen
- [Rules](docs/rules.md): when a token is shown, what counts as a win or a rug
- [Commands](docs/commands.md): all the options
- [Data files](docs/data.md): what is recorded, field by field

## Prefer the terminal?

The same analyses, with more options. They read what pumpwatch recorded in the `data`
folder: the longer it runs, the more the numbers mean.

| Command | What it shows |
| --- | --- |
| `pumpwatch report` | what happened to the tokens, and what buying all of them would give |
| `pumpwatch creators` | results by track record of the creator |
| `pumpwatch strategies` | thousands of buying and selling rules, best first |
| `pumpwatch pings` | what the tokens of the dashboard did next |
| `pumpwatch wallets` | most profitable wallets, and how fast they buy |
| `pumpwatch wallet ADDRESS` | how one wallet trades, from its history on Solana |
| `pumpwatch peek` | current price of the latest tokens |

## Good to know

- **It downloads a lot**, around 2 GB per hour, because it receives every pump.fun
  trade.
- **You can use your own Solana RPC.** With the public one, trades arrive a second
  or two late, about 2% of them are missed, and the graduation ping does not work
  because this server does not list the holders of a token. To use another one, set
  these two variables:

  | Variable | Example |
  | --- | --- |
  | `SOLANA_RPC_URL` | `https://my-rpc.example` |
  | `SOLANA_RPC_WS` | `wss://my-rpc.example` |

- **To receive the tokens on Discord**, create a webhook in the settings of your
  channel and put its address in the variable `DISCORD_WEBHOOK_URL`. Keep this address
  for yourself: anyone who has it can write in your channel.
- **Names are shown as they are.** Anyone can launch a token with any name, and
  pumpwatch does not filter them.
- **Only tokens paid in SOL are followed.** Those paid with USDC or with another
  token are left out.
- **This is a tool, not financial advice.** A token on the dashboard is worth a
  look, nothing says that its price will go up. And a strategy that worked on past
  prices can do worse on the next ones.

## Development

```
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
```

The tests need no network. They replay trades through the real collector with a
fake clock.

<details>
<summary>Where things are in the code</summary>

```
src/pumpwatch/
  collector.py    listens to both sources and follows each token
  tokens.py       what is known about a token: price, buyers, creator
  creators.py     record of each creator
  signals.py      rules that put a token on the dashboard
  solana.py       decodes the transactions
  config.py       all the thresholds
  analysis/       one file per analysis command
  dashboard/      the web page and its small server
  alerts.py       messages on Discord
  demo.py         replays the recording of the demo
```

</details>

## License

[MIT](LICENSE)
