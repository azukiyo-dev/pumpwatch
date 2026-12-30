import pytest
from conftest import address, outcome

from pumpwatch.analysis.data import NoData, load_outcomes, read_trades, trades_between
from pumpwatch.analysis.pings import after_ping
from pumpwatch.analysis.returns import Costs, average_return, exit_multiple, returns
from pumpwatch.analysis.strategies import Replay, evaluate, is_solid
from pumpwatch.analysis.token import biggest_buyers, moments
from pumpwatch.analysis.wallets import read_positions, summarize
from pumpwatch.store import Store

FREE = Costs(0, 0, 0)


def test_take_profit_is_filled_at_its_level():
    assert exit_multiple(outcome((1, 1.2), (2, 5), (3, 0.1)), 3, None, 0) == 3


def test_stop_loss_is_filled_at_the_real_price():
    assert exit_multiple(outcome((1, 1.2), (2, 0.2)), 3, 0.85, 0) == 0.2


def test_what_comes_first_wins():
    assert exit_multiple(outcome((1, 0.8), (2, 5)), 3, 0.85, 0) == 0.8


def test_sold_at_the_end_otherwise():
    assert exit_multiple(outcome((1, 1.2), (2, 0.9)), 3, None, 0) == 0.9


def test_buying_higher_makes_the_take_profit_harder():
    assert exit_multiple(outcome((1, 3.0), (2, 1.0)), 3, None, 0.30) == pytest.approx(1 / 1.3)


def test_costs():
    assert returns([outcome((1, 3))], 3, Costs(0, 0.35, 0.04)) == [
        pytest.approx(3 * 0.65 * 0.96 - 1)
    ]
    assert average_return([], 3, FREE) == 0


def test_replay_exits():
    trade = Replay(outcome((5, 1.0), (20, 1.4), (40, 0.6), (100, 3.0), (400, 0.5)), 10)
    assert trade.entry_price == 1.0
    assert trade.sell(1.3, 0.85, None, None) == 1.3
    assert trade.sell(2.0, 0.85, None, None) == 0.6
    assert trade.sell(2.0, None, None, 60) == 0.6
    assert trade.sell(2.0, None, None, 300) == 2.0
    assert trade.sell(None, None, None, 30) == 0.6
    assert trade.sell(None, 0.5, None, None) == 0.5
    assert trade.sell(3.0, None, 0.5, None) == 0.6
    assert trade.sell(None, 0.5, 0.35, 300) == 0.6
    assert trade.sell(None, None, 0.5, 30) == 0.6


def test_lucky_rules_are_not_solid():
    up = [outcome((1, 1.0), (30, 4.0)) for _ in range(10)]
    down = [outcome((1, 1.0), (30, 0.2)) for _ in range(10)]
    lucky = evaluate(up + down, min_tokens=20)
    assert lucky[0]["average"] > 0
    assert not any(is_solid(rule) for rule in lucky)
    assert any(is_solid(rule) for rule in evaluate(up + up, min_tokens=20))


def test_best_price_after_a_ping_ignores_what_came_before():
    ping = {"tier": "late180", "mult_at_ping": 2.0}
    path = [[10, 8.0], [170, 2.0], [200, 3.0], [300, 1.0]]
    assert after_ping(ping, path, 1.0) == (1.5, 0.5)


def test_tokens_still_moving_after_15_minutes_count_too(market):
    winner, loser, recent = address(20), address(21), address(22)
    market.launch(mint=winner)
    market.now += 5
    market.launch(mint=loser)
    with pytest.raises(NoData):
        load_outcomes(market.store)
    market.now += 5
    market.buyers(20, mint=20, mult=4)
    market.wait(900)
    market.launch(mint=recent)
    market.collector.save()
    first, second = load_outcomes(market.store)
    assert (first["mint"], first["win"], first["final_mult"]) == (winner, True, 4)
    assert first["snap"]["30"]["buyers"] == 20
    assert (second["mint"], second["win"]) == (loser, False)

    market.wait(7200)  # finished, but the saved state is older
    assert [o["mint"] for o in load_outcomes(market.store)][:2] == [winner, loser]


def test_wallet_profit():
    trades = [
        [100, "a", "w", 1, 1.0, 30],
        [110, "a", "w", 0, 3.0, 90],
        [200, "b", "w", 1, 1.0, 30],
        [230, "b", "w", 0, 0.5, 20],
    ]
    [wallet] = summarize(read_positions(trades), {"a": 99, "b": 195}, min_tokens=2)
    assert wallet.profit == pytest.approx(1.5)
    assert wallet.delay == 3
    assert wallet.hold == 20


def test_best_price_after_a_ping_is_never_below_the_final_one():
    ping = {"mult_at_ping": 2, "age_s": 30, "tier": "early"}
    assert after_ping(ping, [[10, 2]], 2.1) == (1.05, 1.05)


def test_trades_of_a_period(tmp_path):
    store = Store(tmp_path)
    assert list(trades_between(store, 0, 10)) == []
    with open(store.path("trades.jsonl"), "w") as file:
        for at in range(20_000):
            file.write(f'[{at}.0,"mint","wallet",1,0.5000,30.00]\n')
        file.write('[20000.0,"mint","wal')
    found = [trade[0] for trade in read_trades(trades_between(store, 7000, 7100))]
    assert found == list(range(7000, 7101))
    assert len(list(trades_between(store, 0, 1e9))) == 20_000
    assert list(trades_between(store, 30_000, 40_000)) == []


def test_token_history():
    trades = [
        [0.5, "early", 1, 2.0, 30],
        [0.6, "creator", 1, 1.0, 33],
        [20, "late", 1, 0.5, 60],
        [40, "early", 0, 3.0, 45],
    ]
    first, second = biggest_buyers(trades, "creator")[:2]
    assert (first["wallet"], first["spent"], first["received"]) == ("early", 2, 3)
    assert first["at_launch"] and not first["is_creator"]
    assert second["is_creator"]
    ages = {moment["age"]: moment for moment in moments(trades, "creator", 30)}
    assert list(ages) == [15, 30, 40]
    assert (ages[15]["buyers"], ages[15]["holding"], ages[15]["mult"]) == (2, 1, 1.1)
    assert (ages[40]["sellers"], ages[40]["holding"], ages[40]["mult"]) == (1, 1, 1.5)
