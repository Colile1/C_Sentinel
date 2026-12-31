"""
worker.py - run one job again and again on its own thread.

Author: Colile
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

_logger = logging.getLogger(__name__)

_STOP_TIMEOUT_SECONDS = 5.0


class Worker:
    """
    Purpose: a timer whose job may fail without ending it.
    Inputs:  name - for the thread and the log. interval - seconds between
             runs. job - returns True when it should run again at once.
    Output:  an object with `start` and `stop`.
    """

    def __init__(self, name: str, interval: float, job: Callable[[], bool]) -> None:
        self._name = name
        self._interval = interval
        self._job = job
        self._stopping = threading.Event()
        self._failing = False
        self._thread = threading.Thread(target=self._loop, name=name, daemon=True)

    def start(self) -> None:
        """Purpose: begin. Inputs: none. Output: None."""
        self._thread.start()

    def stop(self) -> None:
        """Purpose: end after the current run, or stop waiting for it after a
        few seconds. Inputs: none. Output: None."""
        self._stopping.set()
        self._thread.join(_STOP_TIMEOUT_SECONDS)

    def _loop(self) -> None:
        """Purpose: the thread. Inputs: none. Output: None, once stopped."""
        wait = 0.0
        while not self._stopping.wait(wait):
            wait = 0.0 if self.run_once() else self._interval

    def run_once(self) -> bool:
        """Purpose: one run. A failure is logged when it starts and when it
        ends, not every few seconds between. Inputs: none. Output: whether to
        run again at once."""
        try:
            more = self._job()
        except Exception as exc:  # noqa: BLE001 - the next run may succeed
            if not self._failing:
                _logger.warning("%s is failing and will keep trying: %s", self._name, exc)
            self._failing = True
            return False
        if self._failing:
            _logger.warning("%s works again", self._name)
        self._failing = False
        return more
