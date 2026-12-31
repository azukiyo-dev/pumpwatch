# Data files

Everything is in the `data` folder. The `.jsonl` files have one JSON object per
line and only grow, so any tool can read them, even during the recording.

| File | Content |
| --- | --- |
| `creations.jsonl` | every launch, with the original message in `raw` |
| `candidates.jsonl` | launches whose creator is not a known spammer |
| `outcomes.jsonl` | what happened to each token, written when its tracking ends |
| `pings.jsonl`, `late_pings.jsonl` | tokens shown on the dashboard |
| `trades.jsonl` | every pump.fun trade paid in SOL, by far the biggest file |
| `watched_trades.jsonl` | trades and launches of the followed wallets |
| `creators.json` | record of each creator |
| `followed.json` | wallets followed with the buttons of the dashboard |
| `tracked.json` | tokens being followed, to resume after a restart |
| `live.json`, `status.json` | what the dashboard needs to know right now |
| `collector.log` | what the collector printed |
| `background.json`, `background.lock`, `background.log` | written by `pumpwatch start`: since when it runs, that it runs, and what went wrong |

Prices are market caps in SOL. A field that ends with `_mult` is a multiple of the
first price. Fields that end with `_s` are seconds since the launch, and `ts` or
`unix` is the date of the line.

## trades.jsonl

A list instead of an object, to save space:

```
[unix time, token, wallet, 1 for a buy or 0 for a sale, SOL, market cap after the trade]
```

## outcomes.jsonl

| Field | Meaning |
| --- | --- |
| `mint`, `symbol`, `creator` | the token and the wallet that launched it |
| `candidate` | false if the creator was a known spammer at the launch |
| `mcap0_sol` | first price |
| `max_mult`, `t_max_s` | best price, and when |
| `final_mult` | price at the end of the tracking |
| `path` | price over time, `[seconds, multiple]`, one point per change of 1% |
| `snap` | state after 15, 30, 60, 180, 300 and 900 seconds: price, buyers, sellers, SOL in and out, wallets still holding, whether the creator sold |
| `win`, `migrated` | see [rules.md](rules.md) |
| `extended` | followed for 2 hours instead of 15 minutes |
| `progress`, `progress_peak` | share of the curve that was bought, and the same guessed from the best price |
| `buyers`, `sellers` | number of different wallets |
| `buy_sol`, `sell_sol` | total amounts |
| `net_holders` | wallets still holding at the end |
| `n_dust_buys` | buys under 0.01 SOL |
| `bundle_pct` | share of the supply bought in the first 1.5 seconds by other wallets than the creator |
| `dev_sold_sol`, `t_dev_sell` | what the creator sold, and when it started |
| `first_trades` | the first 20 trades, `[seconds, "b" or "s", SOL]` |
| `n_ticks`, `n_polls` | how many times the price was received, and read on the blockchain |
| `meta` | links and description given by the creator, for tokens with 5 buyers or more |

## watched_trades.jsonl

| Field | Meaning |
| --- | --- |
| `side` | `buy`, `sell` or `launch` |
| `wallet`, `mint`, `symbol` | who, and which token |
| `sol`, `mcap_sol` | amount, and price after the trade |

## Pings

Same names as above when the meaning is the same, and:

| Field | Meaning |
| --- | --- |
| `tier` | `early`, `late180` or `grad` |
| `age_s`, `mult_at_ping`, `mcap_sol` | age and price at the ping |
| `sol_per_buyer`, `dust_share` | used to spot fake buyers |
| `creator_prior`, `creator_winrate` | launches of the creator before this one, and share of wins |
| `creator_rugs` | rugs of the creator so far |
