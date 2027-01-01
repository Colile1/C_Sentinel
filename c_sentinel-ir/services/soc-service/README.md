# services/soc-service/

Watches the other services. It receives their security events, runs the detection rules over them, keeps
the alerts, and copies events and alerts into the knowledge graph. Nobody has to press anything.

Direct port 8004, on this machine only. It is not routed through Kong. Its database is `soc_db`.

## How an event becomes an alert

1. Each service and Kong send their events to `POST /api/v1/events`.
2. A new event is stored once. A repeated one is ignored, and a malformed one is kept in `rejected_events`.
3. Every 5 seconds the detection job runs the rules from `soc/rules/` over the events they have not seen.
4. A firing that shares evidence with a known alert updates it. Otherwise it is a new alert.
5. A second job, also every 5 seconds, writes what is new to Neo4j under the same alert IDs.

Once an hour a third job deletes ordinary events that arrived more than 30 days ago, here and in the graph.
Alerts, the events they cite, and the events that raised or escalated an incident are kept. Change the age with
`EVENT_RETENTION_DAYS`; 0 keeps everything.

## Files

| File | Responsibility |
|------|----------------|
| `app/main.py` | Builds the application and mounts the routes. |
| `app/settings.py` | How often the jobs run, and whether the graph is fed. |
| `app/database.py`, `app/models.py`, `app/migrations/` | Its database, tables and their numbered changes. |
| `app/repositories/event_repository.py` | The only code that touches the events table. |
| `app/repositories/alert_repository.py` | Alerts, with the interface of `soc.alert_service.store.AlertStore`, so the shared alert routes serve them unchanged. |
| `app/services/ingest_service.py` | Sorts what arrives into stored, repeated and refused. |
| `app/services/detection_service.py` | Runs the rules, as of the second each new event happened. |
| `app/services/alert_recorder.py` | Decides whether a firing is a new alert or one already known. |
| `app/services/graph_service.py` | Loads the graph in small batches. |
| `app/services/retention.py` | Deletes old events that nothing relies on. |
| `app/services/health_watch.py` | Turns a Consul check that keeps failing into an event. |
| `app/services/worker.py`, `app/services/background.py` | The timer, and the jobs it runs. |
| `app/routers/` | The event routes, and who may use them. |

## Routes

| Route | Who |
|-------|-----|
| `POST /api/v1/events` | The services and Kong, with the shared secret in `X-Ingest-Token` |
| `GET /api/v1/events` | Analyst or admin. Filters: `eventType`, `service`, `user`, `correlationId`, `limit` |
| `GET /api/v1/alerts`, `GET /api/v1/alerts/{id}` | Analyst or admin |
| `PATCH /api/v1/alerts/{id}/status` | Analyst or admin |

## What happens when something is down

- **This service:** the others carry on. Their events wait in memory, and past the limit they are dropped and
  counted in `sentinel_events_dropped_total`. Every event is still in their logs.
- **Neo4j:** detection carries on, and the graph catches up when it returns.
- **Consul:** failing health checks are not seen. Everything else works.

## Limits

- Run one copy. Two would both run the rules and could raise the same alert twice.
- Alerts and their evidence are never deleted.
- It sends no events about itself, because each one it received would cause another.

Tests: `python scripts/run_tests.py soc-service`. They need no container.
