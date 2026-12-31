import re
from pathlib import Path

import pytest
from conftest import address

from pumpwatch.cli import build_parser, main


@pytest.fixture
def folder(market):
    """A small data folder made by the real collector."""
    for number in range(40):
        mint = 5000 + number
        market.launch(mint=address(mint), creator=address(9000 + number))
        market.now += 5
        market.buyers(20, mint=mint, mult=1.5)
        market.wait(30)
        market.buyers(5, mint=mint, mult=0.5, is_buy=False)
    market.wait(900)
    market.collector.save()
    return str(market.store.folder)


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (["report"], "Every token: 40 tokens"),
        (["creators"], "first launch"),
        (["strategies", "--min-tokens", "10"], "rules tried on 40 tokens"),
        (["pings"], "early: 40 pings"),
        (["wallets"], "Most profitable"),
    ],
)
def test_analyses(folder, capsys, command, expected):
    assert main(["--data", folder, *command]) == 0
    assert expected in capsys.readouterr().out


@pytest.mark.parametrize(
    "command", ["report", "creators", "strategies", "pings", "wallets", "peek"]
)
def test_clear_message_without_data(tmp_path, capsys, command):
    assert main(["--data", str(tmp_path), command]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.startswith("No ")


def test_wrong_wallet(tmp_path, capsys):
    assert main(["--data", str(tmp_path), "wallet", "hello"]) == 1
    assert "not a valid Solana address" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["--data", str(tmp_path), "collect", "--watch", "hello"])


@pytest.mark.parametrize(("page", "count"), [("README.md", 11), ("docs/commands.md", 15)])
def test_documented_commands_exist(page, count):
    text = (Path(__file__).parent.parent / page).read_text(encoding="utf-8")
    blocks = "\n".join(re.findall(r"```\n(.+?)```", text, re.DOTALL))
    commands = re.findall(r"^pumpwatch (.+)", blocks, re.MULTILINE)
    commands += re.findall(r"`pumpwatch ([a-z].+?)`", text)
    assert len(commands) == count
    for command in commands:
        build_parser().parse_args(command.replace("ADDRESS", address(1)).split())
