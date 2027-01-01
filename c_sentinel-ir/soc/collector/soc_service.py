"""
soc_service.py - read the running stack's events and alerts from soc-service.

What the console and the command-line tools use for "live". They run on the
host, so they read the published port and make their own short-lived token from
the signing key in deploy/.env.

Author: Colile
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from common.deploy_env import load_deploy_env
from common.errors import DependencyUnavailableError, NotFoundError
from common.events import SecurityEvent, Severity
from common.permissions import Role
from common.tls import shared_tls_context
from common.tokens import issue_token
from soc.alert_service.models import Alert, AlertStatus
from soc.collector.reader import parse_event

DEFAULT_URL = "http://127.0.0.1:8004"
#: The most events soc-service returns at once.
MAX_EVENTS = 5000

_TIMEOUT_SECONDS = 10.0
_TOKEN_MINUTES = 5
_ALERT_FIELDS = {
    field.serialization_alias or name: name for name, field in Alert.model_fields.items()
}


def _parse_alert(obj: dict[str, Any]) -> Alert:
    """Purpose: an alert from its published form. Inputs: obj. Output: it."""
    return Alert.model_validate({_ALERT_FIELDS[key]: value for key, value in obj.items()})


class SocServiceClient:
    """
    Purpose: soc-service's stored events and alerts. Its alert methods are those
             of `soc.alert_service.store.AlertStore` that the alert routes use,
             so the console can serve live alerts through the same routes.
    Inputs:  url - the service, or SOC_SERVICE_URL, or the published port.
             transport - injected by tests instead of a network.
    Output:  each method raises `DependencyUnavailableError` when the service
             does not answer as expected.
    """

    def __init__(self, url: str | None = None, transport: httpx.BaseTransport | None = None) -> None:
        self._url = url or os.environ.get("SOC_SERVICE_URL") or DEFAULT_URL
        self._transport = transport

    def events(self, limit: int = MAX_EVENTS) -> list[SecurityEvent]:
        """Purpose: the newest stored events. Inputs: limit. Output: events,
        newest first."""
        return [parse_event(obj) for obj in self._call("GET", "/api/v1/events", params={"limit": limit})]

    def list(
        self,
        *,
        severity: Severity | None = None,
        affected_service: str | None = None,
        status: AlertStatus | None = None,
    ) -> list[Alert]:
        """Purpose: stored alerts. Inputs: three optional filters. Output:
        alerts, newest first."""
        filters = {
            "severity": severity and severity.value,
            "affectedService": affected_service,
            "status": status and status.value,
        }
        wanted = {name: value for name, value in filters.items() if value}
        return [_parse_alert(obj) for obj in self._call("GET", "/api/v1/alerts", params=wanted)]

    def get(self, alert_id: str) -> Alert:
        """Purpose: one alert. Inputs: alert_id. Output: it. Raises:
        `NotFoundError`."""
        return _parse_alert(self._call("GET", f"/api/v1/alerts/{alert_id}"))

    def set_status(self, alert_id: str, status: AlertStatus) -> Alert:
        """Purpose: change an alert's status. Inputs: alert_id, status.
        Output: the changed alert. Raises: `NotFoundError`."""
        path = f"/api/v1/alerts/{alert_id}/status"
        return _parse_alert(self._call("PATCH", path, json={"status": status.value}))

    def _call(self, method: str, path: str, **options: Any) -> Any:
        """Purpose: one authorised request. Inputs: method, path and httpx
        options. Output: the decoded body."""
        try:
            with httpx.Client(
                base_url=self._url, timeout=_TIMEOUT_SECONDS, transport=self._transport,
                verify=shared_tls_context(),
                headers={"Authorization": f"Bearer {self._token()}"},
            ) as client:
                response = client.request(method, path, **options)
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            raise DependencyUnavailableError(
                f"soc-service does not answer at {self._url}. Is the stack running?",
                {"dependency": "soc-service"},
            ) from exc
        if response.status_code == 404:
            raise NotFoundError("soc-service has no such record.", {"path": path})
        if response.status_code >= 400:
            raise DependencyUnavailableError(
                f"soc-service answered {response.status_code}.", {"dependency": "soc-service"}
            )
        return response.json()

    @staticmethod
    def _token() -> str:
        """Purpose: act as the analyst using this machine. Inputs: none; reads
        JWT_SECRET, from deploy/.env when it is not set. Output: a token."""
        load_deploy_env()
        secret = os.environ.get("JWT_SECRET", "")
        if not secret:
            raise DependencyUnavailableError(
                "JWT_SECRET is not set, so soc-service cannot be read. "
                "Run  python scripts/manage.py setup  first.",
                {"dependency": "soc-service"},
            )
        return issue_token(
            username="soc-console", role=Role.ANALYST.value, secret=secret,
            algorithm=os.environ.get("JWT_ALGORITHM", "HS256"), expiry_minutes=_TOKEN_MINUTES,
        )
