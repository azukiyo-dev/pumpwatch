"""The collection in the background: start, stop, status, and start again after a crash."""

import json
import sys
import threading
import time

import pytest

from pumpwatch import background
from pumpwatch.background import Keeper, Lock, held
from pumpwatch.cli import main

# Works until its input closes, like `pumpwatch run` in the background.
QUIET = "import sys; print('ready', flush=True); sys.stdin.read(); print('bye', flush=True)"
CRASH = "import sys; print('crash', flush=True); sys.exit(3)"


def keeper(folder, code):
    return Keeper(folder, [sys.executable, "-c", code], wait=0.05, longest=0.1, beat=0.02)


def until(check, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


def log(folder):
    path = folder / "background.log"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def state(folder):
    try:
        return json.loads((folder / "background.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def run(folder, code):
    thread = threading.Thread(target=keeper(folder, code).run, daemon=True)
    thread.start()
    return thread


def test_a_program_that_stops_is_started_again(tmp_path):
    thread = run(tmp_path, CRASH)
    assert until(lambda: log(tmp_path).count("crash") >= 3)
    assert until(lambda: state(tmp_path).get("restarts", 0) >= 2)
    (tmp_path / "stop").touch()
    thread.join(10)
    assert not thread.is_alive()
    assert "stopped with code 3" in log(tmp_path)


def test_stop_lets_the_program_finish(tmp_path):
    thread = run(tmp_path, QUIET)
    assert until(lambda: "ready" in log(tmp_path))
    assert held(tmp_path)
    assert background.stop(tmp_path) == "Stopped, everything is saved."
    thread.join(10)
    assert "bye" in log(tmp_path)
    assert not held(tmp_path)
    assert not (tmp_path / "stop").exists()


def test_only_one_at_a_time(tmp_path):
    lock = Lock(tmp_path)
    assert held(tmp_path)
    with pytest.raises(OSError, match="already"):
        Lock(tmp_path)
    lock.release()
    assert not held(tmp_path)


def test_status_and_stop_when_nothing_runs(tmp_path, capsys):
    assert main(["--data", str(tmp_path), "status"]) == 1
    assert "Not running" in capsys.readouterr().out
    assert main(["--data", str(tmp_path), "stop"]) == 0
    assert "Nothing was running" in capsys.readouterr().out


def test_status_tells_what_it_does(tmp_path):
    lock = Lock(tmp_path)
    (tmp_path / "background.json").write_text(
        json.dumps({"pid": 12, "started": 1000, "restarts": 1, "port": 9000}), encoding="utf-8"
    )
    lines = ["10:00:00 [status] 12 tokens tracked", "10:00:01 [win] X x3.0"]
    (tmp_path / "collector.log").write_text("\n".join(lines), encoding="utf-8")
    text = background.status(tmp_path, now=1000 + 3 * 3600 + 120)
    lock.release()
    assert "Running for 3 h 2 min" in text
    assert "started again 1 time" in text
    assert "http://localhost:9000" in text
    assert "12 tokens tracked" in text


def test_start_and_stop_for_real(tmp_path, monkeypatch, capsys):
    """Everything but the internet: the program started is a quiet one."""
    monkeypatch.setattr(background, "program", lambda args: [sys.executable, "-c", QUIET])
    real = background.spawn
    seen = []

    def spawn(command, folder):
        # The keeper runs here, so that it sees the quiet program too.
        seen.append(command)
        run(folder, QUIET)

    monkeypatch.setattr(background, "spawn", spawn)
    assert callable(real)
    assert main(["--data", str(tmp_path), "start", "--port", "9001"]) == 0
    assert "http://localhost:9001" in capsys.readouterr().out
    assert seen[0][-3:] == ["keep", "--port", "9001"]
    assert main(["--data", str(tmp_path), "start"]) == 1
    assert "already" in capsys.readouterr().err
    assert main(["--data", str(tmp_path), "stop"]) == 0
    assert not held(tmp_path)
