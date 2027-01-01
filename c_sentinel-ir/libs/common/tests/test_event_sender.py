"""
test_event_sender.py - events reach soc-service, and its absence costs nothing.

Author: Colile
"""

from __future__ import annotations

import json
import logging
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from common import event_sender
from common import service as service_module
from common.config import Settings
from common.event_sender import DROPPED, INGEST_TOKEN_HEADER, SENT, EventSender, build_event_sender
from common.events import EventType, Severity, build_event
from common.logging import EVENT_STREAM_LOGGER, configure_logging, emit_event


@pytest.fixture(autouse=True)
def _quick_and_clean(monkeypatch):
    """Purpose: short retries, and no handler left behind. Inputs: monkeypatch.
    Output: None."""
    monkeypatch.setattr(event_sender, "_FIRST_RETRY_SECONDS", 0.01)
    monkeypatch.setattr(event_sender, "_LONGEST_RETRY_SECONDS", 0.02)
    monkeypatch.setattr(event_sender, "_IDLE_WAIT_SECONDS", 0.01)
    configure_logging("asset-service")
    yield
    logging.getLogger().handlers.clear()
    logging.getLogger(EVENT_STREAM_LOGGER).handlers.clear()


class _SocService:
    """
    Purpose: stand in for soc-service: answer each batch with the next status.
    Inputs:  statuses - an int to answer with, or None for no connection. The
             last one repeats.
    Output:  an httpx transport, plus what it received.
    """

    def __init__(self, *statuses: int | None) -> None:
        self._statuses = list(statuses)
        self.received: list[dict] = []
        self.tokens: set[str] = set()
        self.calls = 0
        self.transport = httpx.MockTransport(self._answer)

    def recover(self) -> None:
        """Purpose: answer normally from now on. Inputs: none. Output: None."""
        self._statuses = [202]

    def _answer(self, request: httpx.Request) -> httpx.Response:
        """Purpose: one reply. Inputs: request. Output: the response."""
        self.calls += 1
        status = self._statuses.pop(0) if len(self._statuses) > 1 else self._statuses[0]
        if status is None:
            raise httpx.ConnectError("refused", request=request)
        if status < 300:
            self.tokens.add(request.headers[INGEST_TOKEN_HEADER])
            self.received += json.loads(request.content)
        return httpx.Response(status)


@pytest.fixture
def start():
    """Purpose: run a sender against a stand-in. Inputs: none. Output: a
    factory; every sender it starts is stopped."""
    running = []

    def _start(soc: _SocService, queue_size: int = 100) -> EventSender:
        sender = EventSender("http://soc", "ingest-secret", queue_size, soc.transport)
        sender.start()
        running.append(sender)
        return sender

    yield _start
    for sender in running:
        sender.stop()


def _emit(count: int) -> list[str]:
    """Purpose: emit events. Inputs: count. Output: their ids."""
    events = [
        build_event(
            service_name="asset-service", event_type=EventType.ASSET_ACCESSED,
            severity=Severity.LOW, endpoint="/api/v1/assets", http_method="GET",
            status_code=200, message="read", correlation_id="corr-1",
        )
        for _ in range(count)
    ]
    for event in events:
        emit_event(event)
    return [event.event_id for event in events]


def _wait_for(condition) -> None:
    """Purpose: wait for the thread. Inputs: condition. Output: None, or a
    failed assertion after five seconds."""
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "the sender did not get there"
        time.sleep(0.005)


def _dropped(reason: str) -> float:
    """Purpose: the drop counter. Inputs: reason. Output: its value."""
    return DROPPED.labels(reason=reason)._value.get()


def test_events_arrive_once_in_order_with_the_token(start):
    """Purpose: the ordinary case. Inputs: start. Output: assertions."""
    soc, before = _SocService(202), SENT._value.get()
    start(soc, queue_size=250)
    ids = _emit(250)
    _wait_for(lambda: len(soc.received) >= 250)
    assert [event["eventId"] for event in soc.received] == ids
    assert soc.tokens == {"ingest-secret"}
    _wait_for(lambda: SENT._value.get() == before + 250)


def test_events_wait_out_an_outage(start):
    """Purpose: a restart of soc-service loses nothing. Inputs: start.
    Output: assertions."""
    soc = _SocService(None)
    start(soc)
    ids = _emit(3)
    _wait_for(lambda: soc.calls >= 3)
    soc.recover()
    _wait_for(lambda: len(soc.received) == 3)
    assert [event["eventId"] for event in soc.received] == ids


def test_a_full_queue_drops_and_counts_without_waiting(start):
    """Purpose: a long outage costs events, never request time. Inputs: start.
    Output: assertions."""
    before = _dropped("queue_full")
    soc = _SocService(None)
    start(soc, queue_size=10)
    started = time.monotonic()
    _emit(500)
    assert time.monotonic() - started < 2
    # Ten wait in the queue and at most one batch of ten is with the thread.
    assert _dropped("queue_full") - before >= 480


@pytest.mark.parametrize("status, attempts", [(401, 1), (500, event_sender._MAX_SERVER_ERRORS)])
def test_a_batch_that_cannot_succeed_is_given_up(start, status, attempts):
    """Purpose: one bad batch must not block the ones behind it.
    Inputs: start, status, attempts. Output: assertions."""
    before = _dropped("refused")
    soc = _SocService(status)
    start(soc)
    _emit(1)
    _wait_for(lambda: _dropped("refused") == before + 1)
    assert soc.calls == attempts
    soc.recover()
    ids = _emit(1)
    _wait_for(lambda: [event["eventId"] for event in soc.received] == ids)


def test_stopping_sends_what_is_waiting():
    """Purpose: a normal restart loses nothing. Inputs: none. Output: assertions."""
    soc = _SocService(202)
    sender = EventSender("http://soc", "t", 100, soc.transport)
    sender.start()
    _emit(50)
    sender.stop()
    assert len(soc.received) == 50
    assert sender not in logging.getLogger(EVENT_STREAM_LOGGER).handlers


def test_stopping_during_an_outage_ends_promptly():
    """Purpose: shutdown must not hang. Inputs: none. Output: assertions."""
    sender = EventSender("http://soc", "t", 100, _SocService(None).transport)
    sender.start()
    _emit(5)
    started = time.monotonic()
    sender.stop()
    assert time.monotonic() - started < 3


def _settings(**changes) -> Settings:
    """Purpose: service settings. Inputs: overrides. Output: Settings."""
    return Settings(**{
        "service_name": "asset-service", "database_url": "sqlite://",
        "jwt_secret": "test-secret-at-least-16", "consul_enabled": False, **changes,
    })


def test_no_address_means_no_sender():
    """Purpose: a service runs alone. Inputs: none. Output: assertions."""
    assert build_event_sender(_settings()) is None


@pytest.mark.parametrize("emits_events, expected", [(True, 1), (False, 0)])
def test_the_service_shell_runs_a_sender_only_where_events_are_emitted(emits_events, expected):
    """Purpose: soc-service must not report to itself. Inputs: the flag and how
    many sender threads it means. Output: assertions."""
    app = service_module.create_service_app(
        "asset-service", settings=_settings(event_sink_url="http://127.0.0.1:9"),
        emits_events=emits_events,
    )

    def _senders() -> int:
        """Purpose: running senders. Inputs: none. Output: their number."""
        return sum(thread.name == "event-sender" for thread in threading.enumerate())

    with TestClient(app) as client:
        assert _senders() == expected
        assert client.get("/health/live").status_code == 200
    assert _senders() == 0
