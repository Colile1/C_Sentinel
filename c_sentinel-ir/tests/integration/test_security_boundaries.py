"""
test_security_boundaries.py - what an outsider can and cannot do to the stack.

The unit tests cover each check alone. These prove the parts agree: Kong names
the real caller, the services believe only Kong, and one caller's rate limit is
not everybody's.

Author: Colile
"""

from __future__ import annotations

import json
import time

import httpx
import pytest

pytestmark = pytest.mark.integration

ASSETS_DIRECT = "http://localhost:8003/api/v1/assets"
INCIDENTS_DIRECT = "http://localhost:8002/api/v1/incidents"
#: Reserved for documentation, so it can never be a real caller.
FORGED_ADDRESS = "198.51.100.77"
LOGIN_LIMIT = 20
WRONG_LOGIN = {"username": "limit-test", "password": "wrong"}

# Run inside a container, whose address differs from the host's.
_LOGIN_FROM_INSIDE = """
import json, urllib.error, urllib.request
request = urllib.request.Request(
    "http://kong:8000/api/v1/auth/login",
    data=json.dumps({"username": "limit-test", "password": "wrong"}).encode(),
    headers={"Content-Type": "application/json"})
try:
    print(urllib.request.urlopen(request, timeout=10).status)
except urllib.error.HTTPError as error:
    print(error.code)
"""


@pytest.mark.parametrize("url", [ASSETS_DIRECT, INCIDENTS_DIRECT])
def test_going_around_the_gateway_gains_nothing(url):
    """A service refuses a caller without a token, whoever they are."""
    assert httpx.get(url, timeout=10).status_code == 401
    assert httpx.post(url, json={}, timeout=10).status_code == 401
    assert httpx.delete(f"{url}/1", timeout=10).status_code == 401


def test_a_made_up_token_is_refused_behind_the_gateway():
    """The service checks the signature itself."""
    headers = {"Authorization": "Bearer not.a.token"}
    assert httpx.get(ASSETS_DIRECT, headers=headers, timeout=10).status_code == 401


def _addresses_logged(compose, correlation_id: str) -> dict[str, set[str]]:
    """Purpose: the source address each service recorded for one request.
    Inputs: the compose runner, the request's id. Output: service -> addresses."""
    found: dict[str, set[str]] = {}
    for line in compose("logs", "--no-log-prefix", "--since", "2m").stdout.splitlines():
        if correlation_id in line and line.startswith("{"):
            entry = json.loads(line)
            if entry.get("sourceIp"):
                found.setdefault(entry["serviceName"], set()).add(entry["sourceIp"])
    return found


def test_a_forged_address_is_not_recorded(anon_client, correlation_id, compose):
    """Neither header lets a caller blame somebody else. Each refusal is reported
    once, by whoever refused: here a login by the service, a missing token by the
    gateway. Both must record the same address."""
    forged = {"X-Forwarded-For": FORGED_ADDRESS, "X-Real-IP": FORGED_ADDRESS}
    anon_client.post("/auth/login", json=WRONG_LOGIN, headers=forged)
    anon_client.get("/assets", headers=forged)
    time.sleep(2)  # the container log driver writes behind the response

    logged = _addresses_logged(compose, correlation_id)
    assert {"auth-service", "api-gateway"} <= set(logged)
    assert logged["auth-service"] == logged["api-gateway"]
    assert not any(address.startswith("198.51.100.") for address in logged["auth-service"])


@pytest.mark.rate_limiting
def test_the_login_limit_is_per_caller_and_cannot_be_dodged(anon_client, compose):
    """A new forged address on every attempt still runs into the limit, and a
    caller elsewhere can still sign in."""
    statuses = []
    # Twice the limit, in case the minute turns over half way.
    for attempt in range(LOGIN_LIMIT * 2 + 1):
        forged = {"X-Forwarded-For": f"198.51.100.{attempt}"}
        statuses.append(anon_client.post("/auth/login", json=WRONG_LOGIN, headers=forged).status_code)
        if statuses[-1] == 429:
            break
    assert statuses[-1] == 429, f"no 429 after {len(statuses)} attempts"

    inside = compose("exec", "-T", "auth-service", "python", "-c", _LOGIN_FROM_INSIDE)
    assert inside.stdout.strip() == "401", inside.stdout + inside.stderr
