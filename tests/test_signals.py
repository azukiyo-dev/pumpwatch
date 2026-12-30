from pumpwatch.signals import holders_flag


def test_biggest_account_is_the_curve():
    assert holders_flag([700e6, 50e6, 40e6]) is None


def test_one_wallet_owns_too_much():
    assert "top 1: 7.0%" in holders_flag([700e6, 70e6])


def test_ten_wallets_own_too_much():
    assert "top 10: 50.0%" in holders_flag([400e6, *[50e6] * 12])


def test_no_holder():
    assert holders_flag([]) is None
