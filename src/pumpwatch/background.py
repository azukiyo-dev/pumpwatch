"""Collect in the background, without a window, for days.

`pumpwatch start` leaves a small keeper running. It starts the collection, and starts it
again when it stops by itself. `pumpwatch stop` asks the keeper to end."""

import contextlib
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

WAIT = 5  # seconds before starting again, doubled after each crash
LONGEST_WAIT = 60
HEALTHY = 600  # after this long without a crash, the wait is short again
BEAT = 0.5
LAST_SAVE = 20  # seconds given to the collection to save and end


class Lock:
    """Held by the keeper as long as it lives. The system frees it, even after a crash."""

    def __init__(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        self._file = (folder / "background.lock").open("a+")
        try:
            if os.name == "nt":
                import msvcrt

                self._file.seek(0)
                msvcrt.locking(self._file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._file.close()
            raise OSError("pumpwatch is already running in the background") from None

    def release(self):
        self._file.close()


def held(folder):
    if not (folder / "background.lock").exists():
        return False
    try:
        Lock(folder).release()
    except OSError:
        return True
    return False


class Keeper:
    def __init__(self, folder, command, port=None, wait=WAIT, longest=LONGEST_WAIT, beat=BEAT):
        self.folder, self.command, self.port = folder, command, port
        self.wait, self.longest, self.beat = wait, longest, beat
        self.restarts, self.started = 0, time.time()

    def run(self):
        lock = Lock(self.folder)
        self._stop_file.unlink(missing_ok=True)
        try:
            with (self.folder / "background.log").open("a", encoding="utf-8") as log:
                self._keep(log)
        finally:
            self._stop_file.unlink(missing_ok=True)
            lock.release()

    @property
    def _stop_file(self):
        return self.folder / "stop"

    def _keep(self, log):
        wait = self.wait
        while True:
            self._write()
            began = time.time()
            # The program ends by itself when its input closes, even if the keeper was killed.
            child = subprocess.Popen(
                self.command, stdin=subprocess.PIPE, stdout=log, stderr=log, **hidden()
            )
            while child.poll() is None and not self._stop_file.exists():
                time.sleep(self.beat)
            if child.poll() is None:
                with contextlib.suppress(OSError):
                    child.stdin.close()
                try:
                    child.wait(LAST_SAVE)
                except subprocess.TimeoutExpired:
                    child.kill()
                return
            if time.time() - began > HEALTHY:
                wait = self.wait
            text = f"stopped with code {child.returncode}, next start in {wait:g} s"
            print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {text}", file=log, flush=True)
            end = time.time() + wait
            while time.time() < end:
                if self._stop_file.exists():
                    return
                time.sleep(self.beat)
            self.restarts += 1
            wait = min(wait * 2, self.longest)

    def _write(self):
        data = {
            "pid": os.getpid(), "started": self.started, "restarts": self.restarts,
            "port": self.port,
        }  # fmt: skip
        fresh = self.folder / "background.tmp"
        fresh.write_text(json.dumps(data), encoding="utf-8")
        with contextlib.suppress(PermissionError):  # someone is reading it
            os.replace(fresh, self.folder / "background.json")


def hidden():
    """No window on Windows, and not tied to this terminal elsewhere."""
    if os.name == "nt":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        return {"creationflags": flags}
    return {"start_new_session": True}


def program(args):
    """The collection, with the options given to `start`."""
    command = [sys.executable, "-m", "pumpwatch", "--data", str(args.data), "run"]
    return [*command, "--until-closed", *options(args)]


def options(args):
    watched = [part for wallet in args.watch for part in ("--watch", wallet)]
    return ["--port", str(args.port), *watched]


def spawn(command, folder):
    with (folder / "background.log").open("a", encoding="utf-8") as log:
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **hidden())


def start(folder, args):
    if held(folder):
        raise OSError("pumpwatch is already running in the background")
    folder.mkdir(parents=True, exist_ok=True)
    base = [sys.executable, "-m", "pumpwatch", "--data", str(Path(args.data).resolve())]
    spawn([*base, "keep", *options(args)], folder)
    end = time.time() + 15
    while not held(folder):
        if time.time() > end:
            raise OSError(f"It did not start, see {folder / 'background.log'}")
        time.sleep(0.1)
    return (
        f"Started in the background. Dashboard: http://localhost:{args.port}\n"
        "`pumpwatch status` tells how it goes, `pumpwatch stop` ends it."
    )


def keep(folder, args):
    Keeper(folder, program(args), args.port).run()


def stop(folder):
    if not held(folder):
        return "Nothing was running in the background."
    (folder / "stop").touch()
    end = time.time() + LAST_SAVE + 10
    while held(folder):
        if time.time() > end:
            raise OSError(f"It does not answer. Its process is {read(folder).get('pid')}.")
        time.sleep(0.1)
    return "Stopped, everything is saved."


def read(folder):
    try:
        return json.loads((folder / "background.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def status(folder, now=None):
    """A few lines about the collection, or None when it does not run."""
    if not held(folder):
        return None
    about = read(folder)
    seconds = int((now or time.time()) - about.get("started", time.time()))
    lines = [f"Running for {seconds // 3600} h {seconds % 3600 // 60} min"]
    restarts = about.get("restarts", 0)
    if restarts:
        lines[0] += f", started again {restarts} time{'s' if restarts > 1 else ''}"
    if about.get("port"):
        lines.append(f"Dashboard: http://localhost:{about['port']}")
    last = last_line(folder / "collector.log", "[status]")
    if last:
        lines.append(last.replace("[status] ", "- "))
    return "\n".join(lines)


def last_line(path, word):
    if not path.exists():
        return None
    with path.open("rb") as file:
        file.seek(max(0, path.stat().st_size - 200_000))
        lines = file.read().decode("utf-8", errors="replace").splitlines()
    return next((line for line in reversed(lines) if word in line), None)


def end_when_closed():
    """Behave as if Ctrl+C was pressed when the keeper closes our input."""
    import _thread

    def wait():
        with contextlib.suppress(OSError, ValueError):
            sys.stdin.read()
        _thread.interrupt_main()

    threading.Thread(target=wait, daemon=True).start()
