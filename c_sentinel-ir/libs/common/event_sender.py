"""
event_sender.py - pass security events on to soc-service, in the background.

A request must never wait for the security system or fail because of it. So
emitting an event only puts it in a queue; one thread empties the queue and
sends it in batches. While soc-service is down the thread keeps retrying, the
queue fills to its limit, and events after that are dropped and counted. Every
event is still on stdout, whatever happens here.

Author: Colile
"""

from __future__ import annotations

import logging
import queue
import threading
from enum import Enum
from typing import Any

import httpx
from prometheus_client import Counter

from common.config import Settings
from common.logging import EVENT_STREAM_LOGGER

INGEST_TOKEN_HEADER = "X-Ingest-Token"
INGEST_PATH = "/api/v1/events"

_logger = logging.getLogger(__name__)

SENT = Counter("sentinel_events_sent", "Security events delivered to soc-service.")
DROPPED = Counter(
    "sentinel_events_dropped", "Security events not delivered to soc-service.", ["reason"]
)

_BATCH_SIZE = 100
_SEND_TIMEOUT_SECONDS = 3.0
_IDLE_WAIT_SECONDS = 0.5
_STOP_TIMEOUT_SECONDS = 5.0
_FIRST_RETRY_SECONDS = 0.5
_LONGEST_RETRY_SECONDS = 10.0
# A server error that repeats this often is about the batch itself. Retrying it
# for ever would block every event behind it.
_MAX_SERVER_ERRORS = 5


class _Result(Enum):
    """How one attempt to send a batch ended."""

    SENT = "sent"
    REFUSED = "refused"
    SERVER_ERROR = "server_error"
    UNREACHABLE = "unreachable"


class EventSender(logging.Handler):
    """
    Purpose: a handler for the event logger that forwards each event.
    Inputs:  url - soc-service's address. token - the ingest secret.
             queue_size - events held while soc-service is away. transport -
             injected by tests instead of a network.
    Output:  a handler with `start` and `stop`.
    """

    def __init__(
        self, url: str, token: str, queue_size: int, transport: httpx.BaseTransport | None = None
    ) -> None:
        super().__init__()
        self._client = httpx.Client(
            base_url=url,
            headers={INGEST_TOKEN_HEADER: token},
            timeout=_SEND_TIMEOUT_SECONDS,
            transport=transport,
        )
        self._queue: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=queue_size)
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, name="event-sender", daemon=True)
        self._available = True

    def emit(self, record: logging.LogRecord) -> None:
        """Purpose: queue one event without ever waiting.
        Inputs: the log record carrying it. Output: None."""
        event = getattr(record, "securityEvent", None)
        if event is None:
            return
        try:
            self._queue.put_nowait(event)
        except queue.Full:
            DROPPED.labels(reason="queue_full").inc()

    def start(self) -> None:
        """Purpose: attach to the event logger and begin sending.
        Inputs: none. Output: None."""
        self._thread.start()
        logging.getLogger(EVENT_STREAM_LOGGER).addHandler(self)

    def stop(self) -> None:
        """Purpose: detach, give the waiting events one last attempt and end.
        Inputs: none. Output: None, within a few seconds."""
        logging.getLogger(EVENT_STREAM_LOGGER).removeHandler(self)
        self._stopping.set()
        self._thread.join(_STOP_TIMEOUT_SECONDS)
        self._client.close()

    def _run(self) -> None:
        """Purpose: the thread's loop. Inputs: none. Output: None, once stopped
        and the queue is empty."""
        while True:
            batch = self._next_batch()
            if batch:
                self._deliver(batch)
            elif self._stopping.is_set():
                return

    def _next_batch(self) -> list[dict[str, Any]]:
        """Purpose: whatever is waiting, up to one batch. Inputs: none.
        Output: the events; empty after a short wait with none."""
        batch: list[dict[str, Any]] = []
        try:
            batch.append(self._queue.get(timeout=_IDLE_WAIT_SECONDS))
            while len(batch) < _BATCH_SIZE:
                batch.append(self._queue.get_nowait())
        except queue.Empty:
            pass
        return batch

    def _deliver(self, batch: list[dict[str, Any]]) -> None:
        """
        Purpose: send one batch, retrying while that can help. soc-service
                 ignores an event it already has, so a retry is always safe.
        Inputs:  batch - the events.
        Output:  None; the events are counted as sent or dropped.
        """
        wait, server_errors = _FIRST_RETRY_SECONDS, 0
        while True:
            result = self._post(batch)
            self._note_availability(result)
            if result is _Result.SENT:
                SENT.inc(len(batch))
                return
            server_errors += result is _Result.SERVER_ERROR
            if result is _Result.REFUSED or server_errors >= _MAX_SERVER_ERRORS:
                _logger.error("soc-service would not take %d events", len(batch))
                DROPPED.labels(reason="refused").inc(len(batch))
                return
            if self._stopping.wait(wait):
                DROPPED.labels(reason="stopped").inc(len(batch))
                return
            wait = min(wait * 2, _LONGEST_RETRY_SECONDS)

    def _post(self, batch: list[dict[str, Any]]) -> _Result:
        """Purpose: one attempt. Inputs: batch. Output: how it ended."""
        try:
            status = self._client.post(INGEST_PATH, json=batch).status_code
        except httpx.HTTPError:
            return _Result.UNREACHABLE
        if status >= 500:
            return _Result.SERVER_ERROR
        return _Result.SENT if status < 300 else _Result.REFUSED

    def _note_availability(self, result: _Result) -> None:
        """Purpose: log an outage once when it starts and once when it ends,
        not on every retry. Inputs: result. Output: None."""
        available = result is not _Result.UNREACHABLE
        if available != self._available:
            self._available = available
            _logger.warning(
                "soc-service answers again" if available
                else "soc-service is unreachable; events are waiting in the queue"
            )


def build_event_sender(settings: Settings) -> EventSender | None:
    """
    Purpose: the sender a service should run.
    Inputs:  settings - the service's configuration.
    Output:  an unstarted sender, or None when no EVENT_SINK_URL is set.
    """
    if not settings.event_sink_url:
        return None
    return EventSender(
        settings.event_sink_url, settings.event_ingest_token, settings.event_queue_size
    )
