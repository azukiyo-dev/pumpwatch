import os

import pytest

from pumpwatch.cli import main
from pumpwatch.dashboard.board import Board
from pumpwatch.store import Store


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path)


def test_save_and_load(store):
    assert store.load("a.json", {}) == {}
    store.save("a.json", {"b": 1})
    assert store.load("a.json", {}) == {"b": 1}
    assert [path.name for path in store.folder.iterdir()] == ["a.json"]


def test_damaged_file_is_never_replaced(store, capsys):
    path = store.path("creators.json")
    path.write_text('{"wallet": ')
    assert main(["--data", str(store.folder), "collect"]) == 1
    assert "creators.json is damaged" in capsys.readouterr().err
    assert path.read_text() == '{"wallet": '


def test_dashboard_keeps_going_with_a_damaged_file(store):
    store.path("creators.json").write_text("{")
    store.path("live.json").write_text("{")
    board = Board(store)
    board.refresh()
    assert board.state()["rows"] == []


def test_save_waits_for_a_file_in_use(store, monkeypatch):
    replace, calls = os.replace, []

    def busy_at_first(source, target):
        calls.append(target)
        if len(calls) < 3:
            raise PermissionError("in use")
        replace(source, target)

    monkeypatch.setattr("pumpwatch.store.os.replace", busy_at_first)
    store.save("a.json", 1)
    assert store.load("a.json", None) == 1


def test_cut_lines_are_skipped(store):
    store.append("a.jsonl", {"b": 1})
    with open(store.path("a.jsonl"), "a", encoding="utf-8") as file:
        file.write('{"b": 2')
    assert list(store.lines("a.jsonl")) == [{"b": 1}]
    assert list(store.lines("missing.jsonl")) == []
