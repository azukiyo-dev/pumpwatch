# Rules

All the numbers below are in [config.py](../src/pumpwatch/config.py). Change them
there to try other rules.

## Following a token

The first price is the market cap announced at the launch. Every other price is
written as a multiple of it: `1.5` means 50% above the launch.

A token is followed for 15 minutes. It gets 2 hours if at that moment it is at 3
times its first price or more, or if a quarter of its curve has been bought.

## Win

A token is a win when it migrates to PumpSwap, or when it doubles thanks to real
buyers. Doubling only counts if:

- at least 15 different wallets bought,
- the creator did not sell more than 3 SOL in the first minute,
- at most 30% of the supply was bought in the first 1.5 seconds by other wallets.

Without these conditions, a creator can fake a win with a few wallets.

## Rug

A token is a rug when it went up by 80% or more, ended at half of its first price
or less, lost at least 35% in one go, and one of these is true:

- there were 4 buys or more in the first second,
- the creator sold within 2 minutes.

## Creators

The record of a creator is what was known before the launch, never what came
after.

- **Spammer:** 4 launches or more, with less than 20% of wins.
- **Rugger:** at least one rug, and at least half as many rugs as wins.

Tokens from spammers are recorded like the others, but they are not candidates.

## Pings

A ping puts a token on the dashboard. There are three moments:

| Ping | When | Conditions |
| --- | --- | --- |
| early | after 30 seconds | 15 buyers, price between x1.15 and x6, creator has not sold |
| late | after 3 minutes | 45 buyers, less than 75 sellers for 100 buyers, 25 wallets still holding |
| graduation | when 35% of the curve is bought | 20 buyers, more buys than sells, no holder above 6%, top 10 below 35% |

A token is refused when its creator is a spammer or a rugger, when more than 30%
of the supply was bought at the launch, or when the buyers look fake: less than
0.05 SOL each on average, or more than 30% of the buys under 0.01 SOL.

A wallet is "still holding" when it put in at least 0.05 SOL more than it took
out. Trading back and forth with many wallets does not raise this number.
