# Strategies

The Strategies page replays a strategy of your choice on every token you recorded.
You put it together from pieces: when to buy, on which conditions, and all the ways
to sell. The result is computed again at each change.

The buttons at the top are examples to start from.

## Buy

First choose where to start: some time after the launch, up to 10 minutes, or the
moment the token shows up on the Live page. Then:

| Choice | It buys |
| --- | --- |
| right away | at that moment, if the conditions are met |
| once the conditions are met | at the first moment they all are |
| a fall from its top | when the price is that far below its highest point since the start |
| a rebound from its low | when the price is that far above its lowest point since the start |
| a rise | when the price is that far above the one of the start |

With the last four, it gives up after the time you choose. Nothing is bought more than
10 minutes after the launch, because most tokens are only followed for 15 minutes. The
only exception is a token that shows up on the Live page later than that.

## Only if

| Condition | Meaning |
| --- | --- |
| Price since launch | between two limits, leave one empty for no limit |
| Buyers | number of different wallets that bought |
| Still holding | wallets that still have money in |
| SOL bought | total of the buys |
| More bought than sold | SOL bought for each SOL sold |
| Bought at launch | share of the supply bought in the first 1.5 seconds, creator excluded |
| Creator has not sold | not a single sale so far |
| Creator's wins | share of its tokens that won, for creators with 2 launches or more |
| Creator's first token | nothing launched before, as far as pumpwatch knows |
| Not a spammer | see [rules.md](rules.md) |

A condition only uses what was known at that moment. The buyers, the holders and the
amounts are saved 15, 30, 60, 180, 300 and 900 seconds after the launch, so a purchase
after 50 seconds relies on the numbers of the 30th second.

## Sell

Use as many as you like. The first one reached sells.

| Piece | It sells |
| --- | --- |
| Take profit | a part of what you bought at a given gain. Add several to sell in steps |
| Take profit, my stake | just enough to get back what you put in, costs included |
| Stop loss | everything left, below a given loss |
| Trailing stop | everything left, when the price falls too far from its highest point since you bought. It can wait for a first gain |
| Break-even stop | everything left at the buying price, once a take profit was reached |
| Time limit | everything left after some time |
| Too slow | everything left, if the gain is still too small after some time |
| Creator sells | everything left, right after the first sale of the creator |

Parts are shares of what you bought: 50% then 50% sells everything. What remains when
the tracking ends is sold at the last price.

## How the prices are chosen

- A take profit is sold at its exact price.
- All the others are sold at the first price seen after the signal. These tokens often
  fall in a single trade, so a stop loss at 50% can sell far lower. The "Why it sold"
  table shows the real average.
- Slippage and fees are then taken off, on every sale.
- Your own trades do not move the price in the replay. With large amounts, raise the
  slippage.
- On mayhem tokens, a pump.fun bot moves the price with very little SOL. The replay uses
  that price, but a real sale could bring in much less.

## Reading the result

"First half" and "Second half" are the start and the end of your recording. A strategy
that only works on one of them was probably lucky.

"Keep to compare" adds the strategy to a list that stays in your browser. Click a line
of the list to open it again.

Click a token in "Trades" to see on its chart where the strategy bought (B) and sold
(S).

"Best rules on your data" tries thousands of simple rules for you. Click one to open
it in the form and build on it. The `pumpwatch strategies` command does the same in the
terminal, see [commands.md](commands.md).
