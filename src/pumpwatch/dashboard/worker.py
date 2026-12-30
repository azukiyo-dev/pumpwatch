"""Run the long calculations in another process."""

import multiprocessing
import signal
import threading
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool


def ignore_ctrl_c():
    signal.signal(signal.SIGINT, signal.SIG_IGN)


class Worker:
    def __init__(self):
        self.pool = None
        self.lock = threading.Lock()

    def start(self):
        with self.lock:
            if self.pool is None:
                context = multiprocessing.get_context("spawn")
                self.pool = ProcessPoolExecutor(1, context, ignore_ctrl_c)
            return self.pool

    def call(self, function, *args):
        """Run the function there, and wait for its result."""
        pool = self.start()
        try:
            return pool.submit(function, *args).result()
        except BrokenProcessPool:
            with self.lock:
                if self.pool is pool:
                    self.pool = None
            return self.start().submit(function, *args).result()

    def stop(self):
        with self.lock:
            if self.pool:
                self.pool.shutdown(wait=False, cancel_futures=True)
                self.pool = None
