# C_Sentinel-IR — Cybersecurity Incident Reporting Platform

**Author:** Colile Sibanda

Sentinel-IR is a containerised microservices system for reporting and triaging cybersecurity
incidents. Analysts authenticate through an auth service, raise incidents against organisational
assets, and every request that crosses the system emits a structured security event carrying a
correlation ID. Phase 2 consumes that event stream: detection rules raise alerts, the alerts and the
application topology are loaded into a Neo4j knowledge graph alongside MITRE ATT&CK threat
knowledge, and a GraphRAG interface answers natural-language security questions with the graph
evidence attached.

The domain was chosen deliberately. In an incident-reporting system the business events *are*
security events, so the Phase 1 data model already produces what the Phase 2 SOC layer needs — no
retrofit, no restructuring.

## What it does

- Routes every client request through a Kong API Gateway that terminates JWT auth, applies rate
  limiting, and stamps a correlation ID onto the request.
- Runs three independently deployable domain services (auth, incident, asset), each owning its own
  PostgreSQL database, discoverable through Consul.
- Emits a canonical structured security event on every request, auth decision, and inter-service
  call, in the exact schema the Phase 2 specification requires.
- Protects the incident to asset dependency with a retry plus circuit breaker so a failing asset
  service degrades the response instead of cascading.
- Exposes Prometheus metrics and health endpoints from every service, scraped and graphed centrally.
- (Phase 2) Detects threats by itself: `soc-service` receives every event, runs the rules every few
  seconds and adds each alert to the Neo4j graph, where questions are answered with cited evidence.
- Puts all of it behind one operator console in the browser: incidents, assets, users, the event
  stream, detection and alert triage, the knowledge graph, GraphRAG, the demo scripts, and a trace
  of every request's correlation ID.

## Layout

| Path | Purpose |
|------|---------|
| `client/` | Minimal demo client that drives the full business workflow |
| `gateway/` | Kong declarative configuration — routes, JWT, rate limiting, correlation ID |
| `registry/` | Consul service registry configuration and per-service registration |
| `libs/common/` | Shared library: config, structured logging, event schema, JWT, resilient HTTP client |
| `services/auth-service/` | Users, login, JWT issue and verify, failed-login events |
| `services/incident-service/` | Incident CRUD, severity workflow, calls asset service |
| `services/asset-service/` | Asset register, criticality, ownership |
| `services/soc-service/` | Stores the security events, runs the detection rules by itself, keeps the alerts |
| `observability/` | Prometheus, Grafana, and the centralised logging configuration |
| `soc/` | **Phase 2** — event collector, detection rules, alert service |
| `kg/` | **Phase 2** — Neo4j graph model, Cypher, loaders |
| `rag/` | **Phase 2** — graph retrieval and grounded answer generation |
| `console/` | Operator console — one browser UI over every feature of both phases (`docs/console.md`) |
| `deploy/` | `docker-compose.yml`, Dockerfiles, environment configuration |
| `docs/` | Build order, API documentation, architecture, patterns, report, demo evidence |
| `tests/` | Cross-service contract and integration tests |
| `scripts/` | Seeding, demo-workflow, and evidence-capture scripts |
| `data/seed/` | Seed data that makes the demo workflow meaningful |

## Quick start

You need Python 3.11 and Docker. The same commands work on Windows, macOS and Linux:

```bash
cd c_sentinel-ir
python scripts/manage.py setup      # once: packages, and deploy/.env with random secrets
python scripts/manage.py start      # start, wait until healthy, seed, load the graph
```

Both print this install's logins. Then open the console, using the environment `setup` created:

```bash
.venv/bin/python -m console.main            # macOS, Linux
.venv\Scripts\python -m console.main        # Windows, or console.bat
```

It runs on http://127.0.0.1:8010 and reaches every feature (see `docs/console.md`). `start
--workflow` also runs the business workflow once, and `stop` stops the stack and keeps its data. On
Windows, `setup.bat`, `start.bat` and `stop.bat` do the same.

The host-side scripts (seed, clients, integration tests, graph loader, RAG) read `deploy/.env`
themselves through `libs/common/deploy_env.py`; a variable already exported in the shell still
wins.

Run the tests:

```bash
python scripts/run_tests.py                            # every unit suite, no containers needed
python scripts/run_tests.py auth soc                   # only these suites
python -m pytest tests/integration                     # requires the stack to be up
```

Use `run_tests.py` rather than a bare `pytest`: the services all name their package `app`, so
each suite needs its own process.

## Reproducibility contract

Every demonstrated result is reproducible from three things: the committed
`deploy/docker-compose.yml`, the pinned `requirements.lock.txt`, and the commit hash. Service
configuration comes only from environment variables declared in `deploy/.env.example` — no hidden
local state, no manually created database rows. `scripts/seed_data.py` is the single source of demo
data, and `client/demo_workflow.py` reproduces the business workflow end to end in one command.

## License

All rights reserved. This repository is public for viewing and assessment purposes only —
see [LICENSE](../LICENSE) at the repository root. No permission is granted to reuse, copy, or
redistribute this code without the author's written permission.
