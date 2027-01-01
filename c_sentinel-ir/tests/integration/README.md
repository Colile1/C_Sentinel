# tests/integration/

End-to-end tests against a running stack. All marked `@pytest.mark.integration` so they stay out of
the fast unit run.

| File | Responsibility |
|------|----------------|
| `conftest.py` | Fixtures: the gateway base URL from the environment, a logged-in bearer token, a per-test correlation ID, and a readiness wait that polls `/health` rather than sleeping |
| `test_workflow.py` | The business workflow: log in, list assets, create an incident against one, read it back, escalate it. Every request goes through the gateway |
| `test_gateway_enforcement.py` | A request without a token to a protected route returns 401 and the upstream service log stays silent — the gateway blocked it, not the service. Exceeding the rate limit returns 429 |
| `test_detection.py` | Five failed logins become one alert about the account and reach the graph with nobody asking. A gateway refusal is one event under one ID. With `soc-service` stopped, incidents are still created at normal speed, and the attack made meanwhile is noticed once it is back |
| `test_security_boundaries.py` | Going around the gateway, made-up tokens, forged addresses and the login limit |
| `test_registry.py` | All four services appear in Consul with passing health checks |
| `test_circuit_breaker.py` | With `asset-service` stopped, incident creation still succeeds with the degraded asset summary, and `CIRCUIT_OPENED` appears in the log. The pattern verified by a test, not only by hand |
| `test_correlation.py` | One correlation ID sent by the client is found in all three services' logs for the same workflow |

The two tests that stop a container run last, and start it again even when they fail.

Done when: the whole file set passes against a freshly built stack, twice in a row.
