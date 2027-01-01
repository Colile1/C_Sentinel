# console/

One browser interface over every Sentinel-IR feature, served in one of two modes:

- **Local** is the operator's console: incidents, assets, users, the platform, events, detection, the
  knowledge graph, questions and the project's own scripts. It listens on this machine only.
- **Public** is the demo for strangers: a guided investigation, events, detection, the graph and
  questions. Nothing else exists in this mode; see [`SECURITY.md`](../../SECURITY.md).

```bat
console.bat                      &rem or: python -m console.main  ->  http://127.0.0.1:8010
```

Public mode needs `PUBLIC_MODE=true`, `CONSOLE_HOST`, and a graph with its own password
(`NEO4J_URI`, `NEO4J_PASSWORD`). `deploy/Dockerfile.console` sets the first two.

It owns no business logic. Business calls go through the Kong gateway; the SOC, graph and RAG
screens call the existing packages in-process; the Platform screen reads Consul and drives
`docker compose` for eight named containers only; the Operations screen runs the project's own
scripts from a fixed catalogue. The Demo guide walks both demo scripts from inside the console. It binds to `127.0.0.1` only, and like the alert and graph
services it is not on the request path and does not register with Consul (D-30).

| File | Responsibility |
|------|----------------|
| `main.py` | Entry point: builds the app for one mode and checks the configuration |
| `public_settings.py` | Refuses an unsafe start, such as a published password |
| `public_api.py` | What the page is told in public mode |
| `workspace.py` | One alert store per visitor |
| `ai_budget.py` | How many answers the AI may phrase, per visitor and per day |
| `http_guard.py` | Security headers and the request size limit |
| `settings.py` | Addresses from the environment, `deploy/.env`, Docker Desktop on `PATH` |
| `gateway_proxy.py` | Relays `/gateway/api/v1/*` to Kong unchanged |
| `stack_status.py` | Health probes, the Neo4j Bolt check, tool links |
| `links.py` | Turns a localhost link into the address a browser needs in GitHub Codespaces |
| `platform_api.py` | Consul registry, containers with stop/start for the services and their databases, per-database tables, gateway probes |
| `soc_api.py` | Events over three sources, rule catalogue, detection runs over the recordings, the live alerts of `soc-service`, an alert's cited events |
| `graph_api.py` | The six queries, graph counts, an alert's neighbourhood, GraphRAG |
| `graph_load_api.py` | Reloading the graph (local only) |
| `actions.py` | The runnable script catalogue |
| `static/` | The page: `start.js` is the guided investigation, `app.js` everything else, `fonts/` its fonts |
| `tests/` | Both modes over HTTP, with no containers running |

The design, the screen-to-feature map, how it was built and verified, and its known limits are in
[`docs/console.md`](../docs/console.md).

```bash
python -m pytest console
```
