from pumpwatch.creators import KEPT_TOKENS, Creators


def creators(**record):
    return Creators({"wallet": record})


def test_unknown_creator():
    assert Creators().reputation("wallet") == (0, 0.0)
    assert not Creators().is_spammer("wallet")
    assert not Creators().is_rugger("wallet")


def test_win_counts_before_the_end_of_the_tracking():
    assert creators(created=2, wins=1, finalized=0).reputation("wallet") == (2, 1.0)
    assert creators(created=4, wins=1, finalized=4).reputation("wallet") == (4, 0.25)


def test_spammer_needs_many_launches_and_few_wins():
    assert creators(created=10, wins=1).is_spammer("wallet")
    assert not creators(created=10, wins=2).is_spammer("wallet")
    assert not creators(created=3, wins=0).is_spammer("wallet")


def test_rugger():
    assert creators(wins=2, rugs=1).is_rugger("wallet")
    assert not creators(wins=5, rugs=1).is_rugger("wallet")


def test_launches_are_counted_but_old_tokens_are_dropped():
    known = Creators()
    for number in range(KEPT_TOKENS + 5):
        known.add_launch("wallet", str(number))
    assert known.get("wallet")["created"] == KEPT_TOKENS + 5
    assert len(known.get("wallet")["tokens"]) == KEPT_TOKENS
