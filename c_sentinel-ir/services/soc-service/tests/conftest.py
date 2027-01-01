"""
conftest.py - soc-service test fixtures.

Most tests drive the services directly on an in-memory SQLite database. The
`client` runs the real application, background detection included, on a SQLite
file. Nothing here needs a container or a network.

Author: Colile
"""

from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

SERVICE_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = SERVICE_ROOT.parents[1]
sys.path[:0] = [str(SERVICE_ROOT), str(PROJECT_ROOT)]

JWT_SECRET = "test-secret-that-is-at-least-32-bytes"
INGEST_TOKEN = "test-ingest-token"

# Read when app.main is imported, so set before any test module is.
os.environ.update(
    DATABASE_URL=f"sqlite:///{Path(tempfile.mkdtemp()) / 'soc.db'}",
    JWT_SECRET=JWT_SECRET,
    EVENT_INGEST_TOKEN=INGEST_TOKEN,
    CONSUL_ENABLED="false",
    CONSUL_URL="http://127.0.0.1:9",
    GRAPH_FEED_ENABLED="false",
    DETECTION_INTERVAL_SECONDS="0.05",
)

from common.events import EventType, SecurityEvent, Severity, build_event  # noqa: E402
from common.tokens import issue_token  # noqa: E402
from soc.collector.reader import stream_events  # noqa: E402

from app.models import Base  # noqa: E402
from app.repositories.alert_repository import AlertRepository  # noqa: E402
from app.repositories.event_repository import EventRepository  # noqa: E402
from app.services.detection_service import detect  # noqa: E402

START = datetime(2026, 9, 4, 12, 0, 0, tzinfo=timezone.utc)
EVIDENCE = PROJECT_ROOT / "docs" / "evidence"


def event_at(seconds: float, **overrides) -> SecurityEvent:
    """Purpose: a failed login some seconds after START. Inputs: seconds, and
    any field to change. Output: the event."""
    fields = {
        "service_name": "auth-service", "event_type": EventType.AUTH_FAILED,
        "severity": Severity.MEDIUM, "endpoint": "/api/v1/auth/login", "http_method": "POST",
        "status_code": 401, "message": "Authentication failed.", "correlation_id": "corr-1",
        "source_ip": "203.0.113.9", "user_id": "analyst-1", **overrides,
    }
    stamp = (START + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return build_event(**fields).model_copy(update={"timestamp": stamp})


@pytest.fixture
def make_event():
    """Purpose: hand tests `event_at`. Inputs: none. Output: the function."""
    return event_at


@pytest.fixture
def recording():
    """Purpose: read a committed recording. Inputs: none. Output: a function
    from file name to its events, in time order."""

    def _read(name: str) -> list[SecurityEvent]:
        """Purpose: one file. Inputs: name. Output: its events."""
        lines = (EVIDENCE / name).read_text(encoding="utf-8").splitlines()
        return sorted(stream_events(lines), key=lambda event: event.timestamp)

    return _read


@pytest.fixture
def session():
    """Purpose: a session on an empty database. Inputs: none. Output: it."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as opened:
        yield opened
    engine.dispose()


@pytest.fixture
def events(session) -> EventRepository:
    """Purpose: the stored events. Inputs: session. Output: the repository."""
    return EventRepository(session)


@pytest.fixture
def alerts(session) -> AlertRepository:
    """Purpose: the stored alerts. Inputs: session. Output: the repository."""
    return AlertRepository(session)


@pytest.fixture
def replay(session, events):
    """Purpose: store events and run detection after every few, as the timer
    would. Inputs: fixtures. Output: a function."""

    def _replay(found: list[SecurityEvent], batch: int = 1) -> None:
        """Purpose: one replay. Inputs: events; batch - events between runs.
        Output: None."""
        for start in range(0, len(found), batch):
            events.add(found[start:start + batch])
            session.commit()
            detect(session)

    return _replay


@pytest.fixture
def token_for():
    """Purpose: a caller's header. Inputs: none. Output: a function of role."""

    def _header(role: str) -> dict[str, str]:
        """Purpose: one header. Inputs: role. Output: it."""
        token = issue_token(
            username=role, role=role, secret=JWT_SECRET, algorithm="HS256", expiry_minutes=5
        )
        return {"Authorization": f"Bearer {token}"}

    return _header


@pytest.fixture(scope="session")
def client():
    """Purpose: the real application, running. Inputs: none. Output: a client.
    One for the whole session, as the background threads start only once."""
    from app.main import app

    with TestClient(app) as running:
        yield running


@pytest.fixture
def ingest(client):
    """Purpose: send events as a service would. Inputs: client. Output: a
    function from JSON values to the response."""

    def _send(values, token: str = INGEST_TOKEN):
        """Purpose: one delivery. Inputs: values, token. Output: response."""
        return client.post("/api/v1/events", json=values, headers={"X-Ingest-Token": token})

    return _send
