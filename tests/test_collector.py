import json
import os

import pytest
from conftest import CREATOR, LAUNCH_MCAP, MINT, address, trade_logs

from pumpwatch.collector import Collector
from pumpwatch.solana import TOTAL_SUPPLY, Curve
from pumpwatch.tokens import thin


def test_token_is_tracked_then_written(market):
    market.launch()
    market.now += 10
    market.trade(mult=1.5)
    market.now += 10
    market.trade(mult=0.9, is_buy=False, sol=0.4)
    market.wait(900)

    [outcome] = market.records("outcomes.jsonl")
    assert market.collector.tokens == {}
    assert outcome["mint"] == MINT
    assert outcome["max_mult"] == pytest.approx(1.5)
    assert outcome["final_mult"] == pytest.approx(0.9)
    assert outcome["t_max_s"] == 10
    assert outcome["path"] == [[10, 1.5], [20, 0.9]]
    assert (outcome["buyers"], outcome["sellers"]) == (1, 1)
    assert not outcome["win"]


def test_every_trade_is_saved_even_for_unknown_tokens(market):
    market.trade(mint=99)
    market.collector.save()
    [(at, mint, wallet, is_buy, sol, mcap)] = market.records("trades.jsonl")
    assert (at, mint, wallet) == (market.now, address(99), address(100))
    assert (is_buy, sol, mcap) == (1, 1.0, pytest.approx(LAUNCH_MCAP, abs=0.01))


def test_failed_transactions_are_ignored(market):
    market.launch()
    market.collector.on_logs({**trade_logs(mult=5, time=1_000_000), "err": {"some": "error"}})
    assert market.token.ticks == 0


def test_repeated_transactions_count_once(market):
    market.launch()
    market.collector.on_logs({**trade_logs(time=1_000_000), "signature": "a"})
    market.collector.on_logs({**trade_logs(time=1_000_000), "signature": "a"})
    market.collector.on_logs({**trade_logs(time=1_000_000), "signature": "b"})
    assert market.token.buys == 2


def test_buys_seen_before_the_launch_count_as_bundled(market):
    market.trade(tokens=TOTAL_SUPPLY // 10)
    market.now += 1
    market.launch()
    assert market.token.bundle_share == pytest.approx(0.1)
    market.now += 5
    market.trade(tokens=TOTAL_SUPPLY // 10)
    assert market.token.bundle_share == pytest.approx(0.1)


def test_buys_at_the_launch_are_spotted_even_if_the_server_is_late(market):
    market.trade(mint=99)
    market.launch()
    market.now += 4
    market.trade(tokens=TOTAL_SUPPLY // 10, late=4)
    market.trade(tokens=TOTAL_SUPPLY // 10, late=1)
    assert market.token.bundle_share == pytest.approx(0.1)
    assert [at for at, _, _ in market.token.first_trades] == pytest.approx([0.5, 3.5], abs=0.1)


def test_clock_of_the_computer_can_be_wrong(market):
    for _ in range(5):
        market.trade(mint=99, late=300)
        market.now += 1
    market.launch()
    market.now += 10
    market.trade(late=300)
    assert market.token.first_trades[0][0] == pytest.approx(10, abs=0.6)
    assert market.collector.behind < 0.6


def test_doubling_is_a_win_only_with_real_buyers(market):
    market.launch()
    market.now += 5
    market.buyers(5, mult=2.5)
    market.wait(2)
    assert not market.token.win
    market.buyers(15, mult=2.5)
    market.wait(2)
    assert market.token.win
    assert market.collector.creators.reputation(CREATOR) == (1, 1.0)


def test_no_win_when_the_creator_dumps(market):
    market.launch()
    market.now += 5
    market.trade(wallet=1, is_buy=False, sol=4)
    market.buyers(20, mult=2.5)
    market.wait(2)
    assert market.token.dev_dumped
    assert not market.token.win


def test_migration_is_a_win(market):
    market.launch()
    market.collector.on_launch_event({"txType": "migrate", "mint": MINT})
    assert market.token.win
    assert market.collector.to_follow.get_nowait() is market.token


def test_migration_read_on_chain(market):
    market.launch()
    market.collector.on_curve(market.token, Curve(mcap=411, complete=True, progress=1, in_sol=True))
    assert market.token.migrated
    assert market.token.progress == 1


def test_token_paid_with_another_token_is_dropped(market):
    market.launch()
    market.collector.on_curve(
        market.token, Curve(mcap=880, complete=False, progress=0, in_sol=False)
    )
    assert market.collector.tokens == {}
    market.wait(900)
    assert market.records("outcomes.jsonl") == []


def test_price_after_the_migration(market):
    market.launch()
    market.collector.pools[b"pool"] = market.token
    market.collector.on_swap(b"pool", LAUNCH_MCAP * 20)
    market.collector.on_swap(b"other", 1)
    assert market.token.mult == pytest.approx(20)


def test_rug_is_remembered(market):
    market.launch()
    market.buyers(4, mult=1.9)
    market.now += 60
    market.trade(mult=0.3, is_buy=False)
    market.wait(900)
    assert market.collector.creators.get(CREATOR)["rugs"] == 1


def test_slow_decline_is_not_a_rug(market):
    market.launch()
    market.buyers(4, mult=1.9)
    for step in range(16):
        market.now += 10
        market.trade(mult=1.9 - step * 0.1, is_buy=False)
    market.wait(900)
    assert market.records("outcomes.jsonl")[0]["final_mult"] == pytest.approx(0.4)
    assert market.collector.creators.get(CREATOR)["rugs"] == 0


def test_lively_token_is_tracked_longer(market):
    market.launch()
    market.trade(mult=4)
    market.wait(900)
    assert market.token.extended
    market.wait(120 * 60)
    assert market.records("outcomes.jsonl")[0]["extended"]


def test_early_ping(market):
    market.launch()
    market.now += 5
    market.buyers(20, mult=1.5)
    market.wait(30)
    [ping] = market.records("pings.jsonl")
    assert ping["tier"] == "early"
    assert ping["buyers"] == ping["net_holders"] == 20
    assert ping["mult_at_ping"] == pytest.approx(1.5)
    assert ping["age_s"] == 35
    assert market.collector.to_describe.get_nowait() is market.token


@pytest.mark.parametrize(
    "options",
    [
        {"sol": 0.001},  # fake buyers
        {"tokens": TOTAL_SUPPLY // 50, "wait": 0},  # 40% of the supply bought at the launch
        {"mult": 8.0},  # too late
        {"mult": 1.0},  # nothing happens
    ],
)
def test_no_early_ping(market, options):
    options = {"mult": 1.5, "wait": 5, **options}
    market.launch()
    market.now += options.pop("wait")
    market.buyers(20, **options)
    market.wait(30)
    assert market.records("pings.jsonl") == []


def test_late_ping_needs_buyers_who_stay(market):
    market.launch()
    market.now += 5
    market.buyers(50, mult=1.5)
    market.wait(180)
    assert [ping["tier"] for ping in market.records("late_pings.jsonl")] == ["late180"]


def test_no_late_ping_when_everyone_sells(market):
    market.launch()
    market.now += 5
    market.buyers(50, mult=1.5)
    market.buyers(45, mult=1.5, is_buy=False)
    market.wait(180)
    assert market.records("late_pings.jsonl") == []


def test_spammer_is_neither_candidate_nor_pinged(market):
    for number in range(4):
        market.launch(mint=address(1000 + number))
    market.launch()
    assert not market.token.candidate
    market.now += 5
    market.buyers(20, mult=1.5)
    market.wait(30)
    assert market.records("pings.jsonl") == []


def test_graduation_waits_for_buyers(market):
    market.launch()
    market.now += 5
    market.trade(mult=2, sold=0.4)
    assert market.collector.to_graduate.empty()
    market.buyers(25, mult=2, sold=0.4)
    assert market.collector.to_graduate.get_nowait() is market.token
    market.trade(mult=2, sold=0.5)
    assert market.collector.to_graduate.empty()


def test_tracking_survives_a_restart(market):
    market.launch()
    market.now += 5
    market.buyers(20, mult=1.5)
    market.wait(30)
    market.collector.save()

    collector = Collector(market.store, clock=lambda: market.now)
    collector.restore()
    token = collector.tokens[MINT]
    assert len(token.buyers) == 20
    assert token.path == [[5, 1.5]]
    assert token.creator_prior == 0
    market.now += 1
    collector.tick()
    assert len(market.records("pings.jsonl")) == 1


def test_migrated_token_is_followed_again_after_a_restart(market):
    market.launch()
    market.collector.on_launch_event({"txType": "migrate", "mint": MINT})
    market.collector.save()
    collector = Collector(market.store, clock=lambda: market.now)
    collector.restore()
    assert collector.to_follow.get_nowait().mint == MINT


def test_watched_wallet(market):
    market.collector = Collector(market.store, watched=[address(100)], clock=lambda: market.now)
    market.trade(sol=2)
    market.trade(wallet=101)
    [trade] = market.records("watched_trades.jsonl")
    assert (trade["wallet"], trade["side"], trade["sol"]) == (address(100), "buy", 2)


def test_live_prices_for_the_dashboard(market):
    market.launch()
    market.now += 5
    market.buyers(20, mult=1.5)
    market.wait(30)
    live = json.loads(market.store.path("live.json").read_text())
    assert live[MINT] == {
        "path": [[5, 1.5]],
        "mult": 1.5,
        "peak_s": 5,
        "buyers": 20,
        "net_holders": 20,
        "dev_sold_sol": 0,
        "t_dev_sell": None,
        "migrated": False,
        "meta": None,
    }


def test_holders_are_unknown_after_a_restart(market):
    market.launch()
    market.now += 5
    market.buyers(20, mult=1.5)
    market.wait(30)
    market.collector.save()
    market.collector = Collector(market.store, clock=lambda: market.now)
    market.collector.restore()
    market.wait(2)
    live = market.store.load("live.json", {})[MINT]
    assert (live["buyers"], live["net_holders"]) == (20, None)


def test_status_for_the_dashboard(market):
    market.launch()
    market.now += 10
    market.buyers(20, late=1)
    market.wait(0)
    status = market.store.load("status.json", None)
    assert status == {
        "unix": market.now,
        "tokens": 1,
        "trades_per_s": 2.0,
        "late_s": pytest.approx(0, abs=1),
        "note": None,
    }


def test_wallets_chosen_on_the_dashboard_are_watched(market):
    market.store.save("followed.json", [address(100), CREATOR])
    market.wait(2)
    market.launch()
    market.trade(wallet=100, sol=0.5)
    market.trade(wallet=101)
    market.store.save("followed.json", [])
    market.now += 1
    os.utime(market.store.path("followed.json"), (market.now, market.now))
    market.wait(2)
    market.trade(wallet=100, is_buy=False)
    launched, bought = market.records("watched_trades.jsonl")
    assert (launched["side"], launched["wallet"], launched["sol"]) == ("launch", CREATOR, None)
    assert (bought["side"], bought["wallet"], bought["symbol"]) == ("buy", address(100), "TEST")


def test_a_damaged_list_of_wallets_does_not_stop_the_collection(market):
    market.store.path("followed.json").write_text("[")
    with pytest.raises(OSError):
        market.wait(2)
    market.launch()
    market.wait(30)
    assert 30 in market.token.snapshots


def test_unknown_launch_formats_are_skipped(market):
    market.collector.on_launch_event({"txType": "create"})
    market.launch(pool="bonk")
    market.launch(marketCapSol=None)
    assert market.collector.tokens == {}


def test_thin_keeps_the_peak_and_the_end():
    path = [[at, 1] for at in range(1000)]
    path[501] = [501, 9]
    short = thin(path, 100)
    assert len(short) <= 103
    assert [501, 9] in short
    assert short[-1] == [999, 1]
