# soc/collector/ — **Phase 2**

Reads security events, validates them against `SecurityEvent`, and holds them where rules can query
them by user, source IP, service and time window. The events come from `soc-service`, from a saved
file, or from the containers' logs.

## Files

| File | Responsibility |
|------|----------------|
| `reader.py` | `stream_events(lines) -> Iterator[SecurityEvent]` — takes any iterable of raw log lines (an open file, `sys.stdin`, the output of `docker compose logs`), skips blank lines, non-JSON lines and application log lines (those carry no `eventType`), and raises `MalformedEventError` on a line that has `eventType` but fails the schema — an off-schema key or a bad field value. `parse_event_line(raw)` does one line and `parse_event(obj)` one decoded object, which is what `soc-service` receives. |
| `soc_service.py` | `SocServiceClient` — reads the events and alerts `soc-service` holds, and changes an alert's status. Signs its own short-lived analyst token with `JWT_SECRET`. |
| `health.py` | `health_events()` — reads Consul's critical health checks (`/v1/health/state/critical`) and returns one `HEALTH_CHECK_FAILED` event per failing check on one of this system's services, named for that service. `events_from_checks(checks)` is the pure half. `soc-service` uses it to record each failure once. `main.collect(args)` adds these to the Docker source; `--no-health` skips them. |
| `store.py` | `EventStore` — in-process append and query: `append`, `extend`, `all_events`, `events_for_user(user_id, since)`, `events_for_ip(ip, since)`, `events_for_service(name, since)`, `by_correlation(correlation_id)`. Every query returns a new list, oldest event first. `since` is an optional timezone-aware UTC `datetime`. The query shapes exist because the Phase 2 rules need exactly these. `parse_timestamp` is the inverse of `common.events.utc_now_iso`. |
| `main.py` | Thin entry point: pick a source, `stream_events` through it into a fresh `EventStore`, print a `Description: value` summary (event count, distinct services, distinct correlation IDs, event types seen). No detection logic. |

## Running it

```bash
# from c_sentinel-ir/ , stack up — the default: what soc-service has stored
python -m soc.collector.main

# the containers' own logs, which need no soc-service
python -m soc.collector.main --docker

# a captured file (offline evidence, tests)
python -m soc.collector.main --file docs/evidence/step12-correlated-logs.jsonl

# a live follow
docker compose -f deploy/docker-compose.yml logs -f --no-color --no-log-prefix | python -m soc.collector.main --stdin
```

## Integration

Depends on `libs/common/events.py` for the schema, and on nothing else in the tree. Read by
`soc/rules`. Never writes back into a domain service. The store here is in-process, because the rules
are pure functions of its contents and a clock (D-25). `soc-service` keeps events in its database and
fills one of these stores with the minutes it is judging.

The event schema names four emitters, and all four are live. `auth-service`, `incident-service`,
`asset-service` and `api-gateway` each write an event to their log and send the same event, under the
same ID, to `soc-service`. Reading the logs with `--docker` therefore gives the same events.

Kong's *ordinary* access log is nginx combined format and carries no `eventType`, so the reader
skips it as an application log line; only the `file-log` lines are events. Kong reports only what it
refused itself. Everything else is in the events of the service that answered, and counting it twice
would mislead the rules. See D-36.

Done when: a `docker compose logs` run of a stack that has served `client/demo_workflow.py` and
`client/failed_login_demo.py` leaves a store whose `by_correlation` returns the whole workflow
across all three services, and whose `events_for_user(user, since=window_start)` returns all five
failed logins for one user inside a five-minute window. Both are covered in `tests/`, and the
workflow query is captured live in `docs/evidence/step14-collector.txt`.
