"""
test_soc_service.py - the tools read events and alerts from a running stack.

Author: Colile
"""

from __future__ import annotations

import httpx
import pytest

from common.errors import DependencyUnavailableError, NotFoundError
from common.events import EventType, Severity, build_event
from common.tokens import decode_token
from kg.loader import main as loader_main
from soc.alert_service.models import Alert, AlertStatus
from soc.collector import main as collector_main
from soc.collector.soc_service import SocServiceClient

_SECRET = "test-secret-that-is-at-least-32-bytes"
_EVENT = build_event(
    service_name="auth-service", event_type=EventType.AUTH_FAILED, severity=Severity.MEDIUM,
    endpoint="/api/v1/auth/login", http_method="POST", status_code=401,
    message="Authentication failed.", correlation_id="corr-1", user_id="analyst-1",
)
_ALERT = Alert(
    timestamp="2026-09-04T12:00:00Z", rule_name="Multiple Failed Logins", severity=Severity.HIGH,
    description="5 failed logins", related_events=(_EVENT.event_id,), recommended_action="Block it.",
)


@pytest.fixture(autouse=True)
def _signing_key(monkeypatch):
    """Purpose: a key that is not the developer's. Inputs: monkeypatch.
    Output: None."""
    monkeypatch.setenv("JWT_SECRET", _SECRET)


def _client(answer) -> SocServiceClient:
    """Purpose: a client whose service is a function. Inputs: answer - from
    request to response. Output: the client."""
    return SocServiceClient("http://soc", httpx.MockTransport(answer))


def test_it_reads_as_an_analyst():
    """The role that may see events, for a few minutes."""
    def _answer(request: httpx.Request) -> httpx.Response:
        """Purpose: check the token. Inputs: request. Output: one event."""
        token = request.headers["Authorization"].removeprefix("Bearer ")
        assert decode_token(token, secret=_SECRET, algorithm="HS256").role == "analyst"
        return httpx.Response(200, json=[_EVENT.to_json_dict()])

    assert _client(_answer).events() == [_EVENT]


def test_alerts_survive_the_journey():
    """What is read back is what was stored."""
    seen = []

    def _answer(request: httpx.Request) -> httpx.Response:
        """Purpose: one alert. Inputs: request. Output: it, or a list of it."""
        seen.append((request.method, request.url.path, dict(request.url.params)))
        body = _ALERT.to_json_dict()
        return httpx.Response(200, json=[body] if request.url.path.endswith("/alerts") else body)

    client = _client(_answer)
    assert client.list(severity=Severity.HIGH, status=AlertStatus.OPEN) == [_ALERT]
    assert client.get(_ALERT.alert_id) == _ALERT
    assert client.set_status(_ALERT.alert_id, AlertStatus.CLOSED) == _ALERT
    assert seen == [
        ("GET", "/api/v1/alerts", {"severity": "HIGH", "status": "OPEN"}),
        ("GET", f"/api/v1/alerts/{_ALERT.alert_id}", {}),
        ("PATCH", f"/api/v1/alerts/{_ALERT.alert_id}/status", {}),
    ]


@pytest.mark.parametrize(
    "status, error", [(404, NotFoundError), (401, DependencyUnavailableError),
                      (500, DependencyUnavailableError)])
def test_a_refusal_is_a_typed_error(status, error):
    """The console turns these into its usual error answers."""
    with pytest.raises(error):
        _client(lambda _: httpx.Response(status, json={})).get("alt-000000000000")


def test_a_stack_that_is_not_running_is_reported_plainly(monkeypatch, capsys):
    """The commonest mistake, for every tool that reads live events."""
    monkeypatch.setenv("SOC_SERVICE_URL", "http://127.0.0.1:9")
    assert collector_main.main([]) == 1
    assert loader_main.main(["--dry-run"]) == 1
    assert capsys.readouterr().err.count("Is the stack running?") == 2


def test_the_loader_keeps_soc_services_alert_ids(monkeypatch, capsys):
    """Running the rules again would give the same alerts other names."""
    monkeypatch.setattr(SocServiceClient, "events", lambda self: [_EVENT])
    monkeypatch.setattr(SocServiceClient, "list", lambda self: [_ALERT])
    writes = dict(loader_main.collect_writes(
        collector_main.collect(collector_main._parse_args([])), SocServiceClient().list()))
    ids = {w.parameters.get("alertId") for w in writes["events"]} - {None}
    assert ids == {_ALERT.alert_id}
    assert loader_main.main(["--dry-run"]) == 0
    assert "Events collected: 1" in capsys.readouterr().out
