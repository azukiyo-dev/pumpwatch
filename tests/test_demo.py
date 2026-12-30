import asyncio
import tempfile
from types import SimpleNamespace

import pytest

from pumpwatch import demo
from pumpwatch.cli import main
from pumpwatch.dashboard import server
from pumpwatch.dashboard.board import Board
from pumpwatch.store import Store


@pytest.fixture
def short(monkeypatch):
    """Only replay five minutes at once, to keep the tests fast."""
    monkeypatch.setattr(demo, "FIRST_SECONDS", 300)


def test_the_demo_goes_through_the_real_collector(short, tmp_path):
    replay = demo.Demo(Store(tmp_path))
    replay.catch_up()
    board = Board(replay.collector.store)
    board.refresh()
    state = board.state()
    assert state["recording"] and state["status"]["note"].startswith("Demo recorded on")
    assert len(state["rows"]) >= 1
    assert all(row["buyers"] >= 15 for row in state["rows"])

    before = replay.collector.trade_count
    replay.play_until(310)
    assert replay.collector.trade_count > before
    replay.close()


def test_the_demo_ends(short, monkeypatch, tmp_path):
    replay = demo.Demo(Store(tmp_path))
    replay.length = 300

    async def stop(seconds):
        raise asyncio.CancelledError

    monkeypatch.setattr(demo.asyncio, "sleep", stop)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(replay.run())
    assert replay.collector.note.endswith("now finished")
    replay.close()


def test_the_command_leaves_nothing_behind(short, monkeypatch, tmp_path, capsys):
    stopped = []

    def start(store, port):
        assert store.path("creations.jsonl").exists()
        return SimpleNamespace(worker=SimpleNamespace(stop=lambda: stopped.append(port)))

    async def interrupted(self):
        raise KeyboardInterrupt

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(server, "start", start)
    monkeypatch.setattr(demo.Demo, "run", interrupted)
    assert main(["demo", "--port", "1234"]) == 0
    assert stopped == [1234]
    assert list(tmp_path.iterdir()) == []
    assert capsys.readouterr().out.endswith("Stopped.\n")
