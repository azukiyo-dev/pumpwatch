import pytest
from conftest import outcome

from pumpwatch.analysis.backtest import Gain, Rule, sum_up, try_rule
from pumpwatch.analysis.returns import Costs
from pumpwatch.analysis.strategies import PRICES, evaluate

FREE = Costs(0, 0, 0)
STAKE = None


def trade(token, spotted=None, **options):
    """Try a rule on one token, bought 10 seconds after the launch and without costs."""
    rule = Rule(**{"start": 10, "costs": FREE, **options})
    trades = try_rule([{"mint": "a", "snap": {}, **token}], rule, spotted)
    return trades[0] if trades else None


def sales(token, **options):
    found = trade(token, **options)
    return [(sale["reason"], sale["share"], sale["price"], sale["held"]) for sale in found["sales"]]


# Selling


def test_several_gains_each_sell_a_part():
    token = outcome((1, 1), (20, 1.6), (30, 2.5), (40, 4), (50, 0.5))
    gains = (Gain(3, 0.25), Gain(1.5, 0.5))
    assert sales(token, gains=gains) == [
        ("gain 1", 0.5, 1.5, 10),
        ("gain 2", 0.25, 3, 30),
        ("end", 0.25, 0.5, None),
    ]
    assert trade(token, gains=gains)["profit"] == pytest.approx(0.75 + 0.75 + 0.125 - 1)


def test_one_jump_can_reach_several_gains():
    token = outcome((1, 1), (20, 10))
    gains = (Gain(2, 0.5), Gain(3, 0.8), Gain(5, 1))
    assert sales(token, gains=gains) == [("gain 1", 0.5, 2, 10), ("gain 2", 0.5, 3, 10)]


def test_getting_the_stake_back_counts_the_costs():
    token = outcome((1, 1), (20, 2), (30, 0))
    costs = Costs(0.10, 0.15, 0.04)
    found = trade(token, gains=(Gain(2, STAKE),), costs=costs)
    assert found["profit"] == 0
    assert found["sales"][0]["share"] == pytest.approx(1.10 / (2 * 0.85 * 0.96), abs=1e-3)
    # Too low to pay the costs: everything is sold
    assert sales(token, gains=(Gain(1.2, STAKE),), costs=costs) == [("gain 1", 1, 1.2, 10)]


def test_trailing_stop_follows_the_top():
    token = outcome((1, 1), (20, 2), (30, 5), (40, 3.6), (50, 3.4), (60, 9))
    assert sales(token, trailing=0.3) == [("trailing stop", 1, 3.4, 40)]
    assert sales(outcome((1, 1), (20, 0.65)), trailing=0.3) == [("trailing stop", 1, 0.65, 10)]


def test_trailing_stop_can_wait_for_a_gain():
    token = outcome((1, 1), (20, 0.6), (30, 1.4), (40, 0.9), (50, 2.1), (60, 1.2))
    assert sales(token, trailing=0.3, trailing_from=2) == [("trailing stop", 1, 1.2, 50)]


def test_the_highest_stop_is_the_one_that_sells():
    token = outcome((1, 1), (20, 0.9), (30, 0.4))
    assert sales(token, stop_loss=0.5, trailing=0.7) == [("stop loss", 1, 0.4, 20)]
    token = outcome((1, 1), (20, 4), (30, 0.4))
    assert sales(token, stop_loss=0.5, trailing=0.7) == [("trailing stop", 1, 0.4, 20)]


def test_stop_at_the_buying_price_after_the_first_gain():
    token = outcome((1, 1), (15, 0.8), (20, 2), (30, 0.95), (40, 5))
    gains = (Gain(2, 0.5), Gain(4, 1))
    assert sales(token, gains=gains, break_even=True) == [
        ("gain 1", 0.5, 2, 10),
        ("break even", 0.5, 0.95, 20),
    ]


def test_tokens_that_do_not_move_can_be_sold_early():
    slow = outcome((1, 1), (20, 1.1), (90, 3))
    assert sales(slow, slow_after=60, slow_gain=1.2) == [("too slow", 1, 1.1, 60)]
    fast = outcome((1, 1), (20, 1.3), (90, 3))
    assert sales(fast, slow_after=60, slow_gain=1.2) == [("end", 1, 3, None)]


def test_selling_with_the_creator_gives_the_price_after_its_sale():
    token = outcome((1, 1), (20, 2), (25, 0.7), (25, 0.6), (40, 0.1), t_dev_sell=25)
    assert sales(token, creator_sells=True) == [("creator sold", 1, 0.6, 15)]
    assert sales({**token, "t_dev_sell": 5}, creator_sells=True) == [("end", 1, 0.1, None)]


def test_what_happens_first_wins():
    token = outcome((1, 1), (40, 1.5), (60, 2.5), (80, 0.4))
    everything = {"gains": (Gain(2, 1),), "stop_loss": 0.5}
    assert sales(token, **everything) == [("gain 1", 1, 2, 50)]
    assert sales(token, **everything, hold=40) == [("time", 1, 1.5, 40)]
    assert sales(token, stop_loss=0.5) == [("stop loss", 1, 0.4, 70)]
    assert sales(token, hold=600) == [("time", 1, 0.4, 600)]


# Buying


def test_spotted_tokens_are_never_bought_before_they_are_shown():
    token = outcome((1, 1), (20, 5), (60, 6))
    assert trade(token, start=None) is None
    found = trade(token, spotted={"a": 35}, start=None)
    assert (found["bought_at"], found["price"]) == (35, 5)
    assert found["profit"] == pytest.approx(6 / 5 - 1)


def test_waiting_for_a_move():
    token = outcome((1, 1), (5, 4), (15, 2), (20, 3), (30, 2.2), (40, 1.4), (50, 1.9), (60, 9))

    def bought(wait, move, **options):
        found = trade(token, wait=wait, move=move, **options)
        return found and (found["bought_at"], found["price"])

    # Moves are measured from the 10th second, when the price is 4
    assert bought("rise", 1.0) == (60, 9)
    assert bought("dip", 0.4) == (15, 2)
    assert bought("dip", 0.6) == (40, 1.4)
    assert bought("rebound", 0.35) == (20, 3)
    assert bought("rebound", 0.35, start=30) == (50, 1.9)
    assert bought("dip", 0.6, within=20) is None


def test_several_prices_at_the_same_moment_count_as_the_last_one():
    token = outcome((1, 1), (20, 0.4), (20, 0.9), (30, 2))
    assert trade(token, wait="dip", move=0.5) is None


def test_buying_as_soon_as_the_conditions_are_met():
    snap = {"15": {"buyers": 3}, "30": {"buyers": 12}, "60": {"buyers": 50}}
    token = outcome((1, 1), (12, 1.2), (25, 1.5), (45, 2.5), snap=snap)
    found = trade(token, wait="ready", min_buyers=10)
    assert (found["bought_at"], found["price"]) == (30, 1.5)
    found = trade(token, wait="ready", min_buyers=10, price_from=2)
    assert (found["bought_at"], found["price"]) == (45, 2.5)
    assert trade(token, wait="ready", min_buyers=99) is None


def test_nothing_is_bought_too_close_to_the_end_of_the_recording():
    token = outcome((1, 1), (650, 0.4))
    assert trade(token, wait="dip", move=0.5, within=900) is None
    late = outcome((1, 1), (1900, 0.4))
    assert trade(late, spotted={"a": 1800}, start=None, wait="dip", move=0.5)["bought_at"] == 1900


def test_conditions_use_what_was_known_when_buying():
    snap = {
        "30": {"buyers": 5, "net_holders": 4, "buy_sol": 3.0, "sell_sol": 1.0},
        "60": {"buyers": 50, "net_holders": 20, "buy_sol": 9.0, "sell_sol": 8.0},
    }
    token = outcome((1, 1), snap=snap, t_dev_sell=50, bundle_pct=0.2)
    for early, later, condition in (
        (False, True, {"min_buyers": 10}),
        (False, True, {"min_holders": 10}),
        (False, True, {"min_bought": 5}),
        (True, False, {"min_ratio": 2}),
        (True, False, {"creator_holds": True}),
        (True, True, {"max_bundle": 0.2}),
        (False, False, {"max_bundle": 0.1}),
    ):
        assert bool(trade(token, start=45, **condition)) is early, condition
        assert bool(trade(token, start=60, **condition)) is later, condition
    assert trade(token, start=1, max_bundle=0.5) is None  # not known yet


def test_conditions_on_the_creator():
    new = outcome((1, 1), candidate=True)
    good = outcome((1, 1), candidate=True, prior=4, winrate=0.5)
    lucky = outcome((1, 1), candidate=True, prior=1, winrate=1)
    spammer = outcome((1, 1), candidate=False, prior=30, winrate=0.02)

    def kept(**condition):
        return [bool(trade(token, **condition)) for token in (new, good, lucky, spammer)]

    assert kept(first_launch=True) == [True, False, False, False]
    assert kept(min_winrate=0.5) == [False, True, False, False]
    assert kept(no_spam=True) == [True, True, True, False]


# Results


def test_same_result_as_the_big_search():
    tokens = [
        outcome((1, 1.2), (20, 1.4), (70, 0.4), (200, 3.0), final=2.5, mint=str(n), snap={})
        for n in range(3)
    ] + [outcome((1, 1.5), (40, 3.2), (300, 0.2), mint="d", snap={})]
    tried = 0
    for found in evaluate(tokens, 2)[::7]:
        if found["filter"] != "any":
            continue
        low, high = {name: (a, b) for name, a, b in PRICES}[found["price"]]
        rule = Rule(
            start=found["entry_s"],
            gains=(Gain(found["take_profit"], 1),) if found["take_profit"] else (),
            stop_loss=found["stop_loss"],
            trailing=found["trailing"],
            hold=found["hold_s"],
            price_from=low,
            price_to=high,
            costs=Costs(found["entry_cost"], found["exit_cost"]),
        )
        result = sum_up(try_rule(tokens, rule))
        assert result["tokens"] == found["tokens"]
        assert result["average"] == pytest.approx(found["average"], abs=1e-3)
        tried += bool(found["trailing"])
    assert tried


def test_sum_up():
    def one(profit, *parts):
        return {
            "profit": profit,
            "sales": [{"reason": r, "share": share, "price": price} for r, share, price in parts],
        }

    result = sum_up(
        [
            one(-1, ("stop loss", 1, 0.2)),
            one(0.5, ("gain 1", 0.5, 2), ("stop loss", 0.5, 0.8)),
            one(2, ("gain 1", 0.5, 2), ("end", 0.5, 4)),
            one(-0.1, ("end", 1, 1)),
        ]
    )
    assert result["levels"] == [1, 0, 0, 1, 0, 0, 1, 1]
    assert result["curve"] == [-1, -0.5, 1.5, 1.4]
    assert (result["first_half"], result["second_half"]) == (-0.25, pytest.approx(0.95))
    assert result["winning"] == 0.5
    assert (result["average_win"], result["average_loss"]) == (1.25, -0.55)
    reasons = {one.pop("reason"): one for one in result["reasons"]}
    assert reasons == {
        "stop loss": {"trades": 2, "sold": 0.375, "price": pytest.approx(0.4)},
        "gain 1": {"trades": 2, "sold": 0.25, "price": 2},
        "end": {"trades": 2, "sold": 0.375, "price": 2},
    }
    assert sum_up([]) == {"tokens": 0}
