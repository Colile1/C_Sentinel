"""
test_public_mode.py - what a stranger on the internet can reach, and cannot.

The first test is the important one: it lists every route public mode serves,
so a route added later stays private until somebody writes it down here.

Author: Colile
"""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from common.errors import ConfigurationError

from console import graph_api, public_api
from console.ai_budget import AiBudget
from console.main import create_app
from console.public_settings import check_startup
from console.workspace import COOKIE_NAME, WorkspaceRegistry

APPROVED_ROUTES = {
    "FILES /",
    "GET /health",
    "GET /health/live",
    "GET /api/v1/alerts",
    "GET /api/v1/alerts/{alert_id}",
    "PATCH /api/v1/alerts/{alert_id}/status",
    "GET /console/api/config",
    "GET /console/api/status",
    "GET /console/api/soc/events",
    "GET /console/api/soc/rules",
    "POST /console/api/soc/detect",
    "GET /console/api/soc/alerts/{alert_id}/events",
    "GET /console/api/graph/queries",
    "GET /console/api/graph/queries/{key}",
    "GET /console/api/graph/summary",
    "GET /console/api/graph/alerts",
    "GET /console/api/graph/neighbourhood",
    "GET /console/api/graph/rag/questions",
    "GET /console/api/graph/rag/demo-question",
    "POST /console/api/graph/rag/ask",
}

DETECT = "/console/api/soc/detect"
ASK = "/console/api/graph/rag/ask"


@pytest.fixture()
def app():
    """Purpose: the public application. Inputs: none. Output: a FastAPI app."""
    return create_app(public_mode=True)


def _visitor(app) -> TestClient:
    """Purpose: one browser with its own cookies, over HTTPS as when hosted.
    Inputs: the app. Output: a TestClient."""
    return TestClient(app, base_url="https://testserver")


def _served_routes(app) -> set[str]:
    """
    Purpose: every method and path an app answers, however it was included.
    Inputs:  the app.
    Output:  a set of "METHOD /path" strings; the page's folder is "FILES /".
    """
    served = set()
    for route in iter_route_contexts(app.routes):
        for method in (route.methods or {"FILES"}) - {"HEAD"}:
            served.add(f"{method} {route.path or '/'}")
    return served


def test_only_approved_routes_are_served(app) -> None:
    """Anything not on the list does not exist in public mode."""
    assert _served_routes(app) == APPROVED_ROUTES


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/console/api/actions"),
        ("POST", "/console/api/actions/unit-tests"),
        ("GET", "/console/api/platform/containers"),
        ("POST", "/console/api/platform/containers/asset-service/stop"),
        ("POST", "/console/api/graph/load"),
        ("GET", "/gateway/api/v1/incidents"),
        ("GET", "/docs"),
        ("GET", "/openapi.json"),
    ],
)
def test_the_dangerous_routes_are_gone(app, method: str, path: str) -> None:
    """The same calls that work locally find nothing here."""
    assert _visitor(app).request(method, path).status_code in (404, 405)


def test_the_live_source_is_refused(app) -> None:
    """There is no stack behind the demo."""
    visitor = _visitor(app)
    assert visitor.get("/console/api/soc/events?source=live").status_code == 422
    assert visitor.post(DETECT, json={"source": "live"}).status_code == 422
    assert visitor.get("/api/v1/alerts?source=live").json() == []


def test_the_page_is_told_nothing_internal(app, monkeypatch: pytest.MonkeyPatch) -> None:
    """No address, username or link leaves through config or status."""
    monkeypatch.setattr(public_api, "bolt_reachable", lambda: False)
    visitor = _visitor(app)
    told = visitor.get("/console/api/config").text + visitor.get("/console/api/status").text
    assert not [word for word in ("localhost", "http", "admin", "7687") if word in told]


def test_visitors_cannot_see_or_clear_each_others_alerts(app) -> None:
    """Two browsers, two workspaces."""
    first, second = _visitor(app), _visitor(app)
    first.post(DETECT, json={"source": "capture"})
    mine = first.get("/api/v1/alerts").json()
    assert mine and second.get("/api/v1/alerts").json() == []

    status = f"/api/v1/alerts/{mine[0]['alertId']}/status"
    assert second.patch(status, json={"status": "CLOSED"}).status_code == 404
    second.post(DETECT, json={"source": "normal"})
    assert first.get("/api/v1/alerts").json() == mine


def test_the_cookie_is_locked_down_and_only_set_when_needed(app) -> None:
    """Reading a page stores nothing; the cookie is unreadable to scripts."""
    visitor = _visitor(app)
    assert "set-cookie" not in visitor.get("/api/v1/alerts").headers
    cookie = visitor.post(DETECT, json={}).headers["set-cookie"].lower()
    assert cookie.startswith(COOKIE_NAME)
    assert all(flag in cookie for flag in ("httponly", "secure", "samesite=lax"))


def test_the_oldest_workspace_is_dropped() -> None:
    """Memory is bounded, and using a workspace keeps it."""
    registry = WorkspaceRegistry(limit=2)
    first, _ = registry.create()
    second, _ = registry.create()
    registry.find(first)
    registry.create()
    assert len(registry) == 2
    assert registry.find(first) is not None and registry.find(second) is None


def test_the_ai_budget_has_two_limits_and_a_new_day() -> None:
    """Per visitor, then for everyone, then reset."""
    day = [date(2027, 1, 1)]
    budget = AiBudget(per_visitor=2, per_day=3, today=lambda: day[0])
    assert [budget.take("a") for _ in range(3)] == [True, True, False]
    assert [budget.take("b") for _ in range(2)] == [True, False]
    day[0] = date(2027, 1, 2)
    assert budget.take("a")


def test_past_the_budget_the_template_answers(app, monkeypatch: pytest.MonkeyPatch) -> None:
    """The visitor still gets an answer; only the phrasing changes."""
    asked_ai = []

    def _record(question: str, use_llm: bool):
        """Purpose: stand in for the answer pipeline. Inputs: as the real one.
        Output: never returns; the route's 500 is not what is tested."""
        asked_ai.append(use_llm)
        raise RuntimeError("stop here")

    monkeypatch.setattr(graph_api, "bolt_reachable", lambda: True)
    monkeypatch.setattr(graph_api, "answer_question", _record)
    app.state.ai_budget = AiBudget(per_visitor=1, per_day=10)
    visitor = TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
    for _ in range(2):
        visitor.post(ASK, json={"question": "Which users?", "use_llm": True})
    assert asked_ai == [True, False]


def test_oversized_input_is_refused(app) -> None:
    """A long question is a 422, a huge body a 413 before it is read."""
    visitor = _visitor(app)
    assert visitor.post(ASK, json={"question": "x" * 301}).status_code == 422
    assert visitor.post(ASK, json={"question": "x" * 40_000}).status_code == 413
    assert visitor.post(ASK, content=iter([b"{}"])).status_code == 413


def test_every_response_carries_the_security_headers(app) -> None:
    """The page may load and contact only its own site."""
    for path in ("/", "/app.js", "/api/v1/alerts"):
        headers = _visitor(app).get(path).headers
        assert "script-src 'self'" in headers["content-security-policy"]
        assert headers["x-content-type-options"] == "nosniff"


ANY_NETWORK = "0.0.0.0"  # noqa: S104 - the value under test, nothing listens on it
SAFE = {"NEO4J_URI": "neo4j+s://example.invalid", "NEO4J_PASSWORD": "a-long-real-password"}


@pytest.mark.parametrize(
    "environment,public_mode,host",
    [
        ({}, True, ANY_NETWORK),
        ({**SAFE, "NEO4J_PASSWORD": "sentinel-graph"}, True, ANY_NETWORK),
        ({**SAFE, "NEO4J_PASSWORD": "CHANGE_ME_neo4j_password"}, True, ANY_NETWORK),
        (SAFE, False, ANY_NETWORK),
    ],
)
def test_unsafe_configurations_do_not_start(environment, public_mode, host) -> None:
    """Missing or published passwords, or the operator console on a network."""
    with pytest.raises(ConfigurationError):
        check_startup(environment, public_mode=public_mode, host=host)


def test_safe_configurations_start() -> None:
    """The two intended ways to run."""
    check_startup(SAFE, public_mode=True, host=ANY_NETWORK)
    check_startup({}, public_mode=False, host="127.0.0.1")
