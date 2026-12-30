"""Read and write the files of the data folder."""

import json
import os
import time
from pathlib import Path


class Store:
    def __init__(self, folder):
        self.folder = Path(folder)

    def path(self, name):
        return self.folder / name

    def append(self, name, record):
        with open(self.path(name), "a", encoding="utf-8") as file:
            file.write(json.dumps(record) + "\n")

    def save(self, name, value, indent=None):
        """Write a JSON file in one step, so a crash never leaves half a file."""
        temporary = self.path(name + ".tmp")
        temporary.write_text(json.dumps(value, indent=indent), encoding="utf-8")
        for _ in range(20):
            try:
                return os.replace(temporary, self.path(name))
            except PermissionError:
                time.sleep(0.05)  # Windows refuses while another program reads the file
        os.replace(temporary, self.path(name))

    def load(self, name, default):
        try:
            return json.loads(self.path(name).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except ValueError:
            message = f"{self.path(name)} is damaged. Repair it, or move it away to start again."
            raise OSError(message) from None

    def lines(self, name):
        """Yield each record of a .jsonl file, skipping lines cut by a crash."""
        try:
            file = open(self.path(name), encoding="utf-8")
        except FileNotFoundError:
            return
        with file:
            for line in file:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
