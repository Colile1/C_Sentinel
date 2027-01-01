# deploy/

Everything needed to run the whole system with one command. Every service is *independently
containerised* — separate containers, separate images, separate lifecycles.

## Files

| File | Responsibility |
|------|----------------|
| `docker-compose.yml` | The stack: Kong, Consul, four services with a PostgreSQL container each, Neo4j, Prometheus and Grafana. Health checks and `depends_on: condition: service_healthy` so `up` reaches a working system unattended |
| `Dockerfile.service` | The shared multi-stage build for a FastAPI service, selected by the `SERVICE_NAME` build argument. One file rather than near-identical ones, per the DRY rule. The `service` stage holds one service; `soc-service` adds `soc/` and `kg/`, which only it needs. Build context is the repository root, because every image needs `libs/` and `requirements.lock.txt` as well as its own `app/` |
| `Dockerfile.console` | The public demo in one container: the console in public mode, running as a normal user. `Dockerfile.console.dockerignore` is an allow-list, so nothing else can end up in the image. `render.yaml` at the repository root deploys it |
| `kong-entrypoint.sh` | Substitutes `$KONG_JWT_SECRET` and `$KONG_EVENT_INGEST_TOKEN` into a rendered copy of `gateway/kong.yml` at container start, then execs Kong's own entrypoint. Exists because Kong 3.7 has no working way to pull a secret into a `jwt_secrets` credential in DB-less mode, and both forms that look like they do fail silently |
| `.env.example` | Every environment variable with a safe placeholder: per-service database name, user and password (the `DATABASE_URL` is assembled from these three in `docker-compose.yml`, so no connection string is checked in), `JWT_SECRET`, token expiry, Consul address, log level, the resilience thresholds, the Grafana admin password, and `BOOTSTRAP_ADMIN_USERNAME` / `BOOTSTRAP_ADMIN_PASSWORD` — the one admin auth-service seeds at startup so `scripts/seed_data.py` has an account to authenticate as (D-23). Copied to `.env`, which is git-ignored; replace every `CHANGE_ME` before a real run. `manage.py start` adds any secret that an older `.env` lacks, such as `SOC_DB_PASSWORD` and `EVENT_INGEST_TOKEN`, and changes nothing else |
| `postgres/init/` | Per-service database initialisation SQL, one file per service database — `auth-db.sql`, `incident-db.sql`, `asset-db.sql`, `soc-db.sql` |

## Running it

```
cp deploy/.env.example deploy/.env          # then replace every CHANGE_ME (JWT_SECRET, the *_DB_PASSWORD values, BOOTSTRAP_ADMIN_PASSWORD)
docker compose --env-file deploy/.env -f deploy/docker-compose.yml build
docker compose --env-file deploy/.env -f deploy/docker-compose.yml up -d
docker compose --env-file deploy/.env -f deploy/docker-compose.yml ps
python scripts/seed_data.py                 # demo users and assets, through the gateway
python client/demo_workflow.py              # the business workflow, end to end
```

`scripts/seed_data.py`, the clients, the integration tests and the graph loader read
`BOOTSTRAP_ADMIN_*` and `NEO4J_*` from `deploy/.env` themselves (`libs/common/deploy_env.py`), so no
export is needed. A value already exported in the shell overrides the file, for example:

```
export $(grep -E '^BOOTSTRAP_ADMIN' deploy/.env | xargs)
```

`setup.bat` / `start.bat` / `stop.bat` in `c_sentinel-ir/` are a quick alternative for Windows:
`start.bat` starts the stack, waits for health, seeds, adds the saved recording to the Neo4j graph, and prints the generated admin, Grafana and Neo4j
credentials at the end of their output every time — a faster path to the same result, not a
replacement for the commands above.

### Build performance and the contended-connection failure

`Dockerfile.service` mounts a BuildKit cache at pip's download directory, shared by all the image
builds. This is the fix for the failure mode where a plain parallel `docker compose build` had
three `pip install` steps each pulling the same ~60 MB of wheels at once, saturating a modest link
and dying with `ReadTimeoutError` or a spurious "No matching distribution":

- **`docker compose build`** (no flag) — the everyday command. First run downloads each wheel once
  into the shared cache; every rebuild after that installs from disk with no network. Fast and safe
  to run in parallel.
- **`docker compose build --no-cache`** — the step-9 verification command, and the *only* one that
  reproduces a genuine clean build. `--no-cache` in Compose deliberately empties the cache mount
  too, so all wheels are re-downloaded. On a contended connection, run it serially so only one
  download is in flight at a time:

  ```
  for s in auth-service incident-service asset-service; do
    docker compose --env-file deploy/.env -f deploy/docker-compose.yml build --no-cache "$s"
  done
  ```

  A serial `--no-cache` run of all three takes about four minutes here and never times out. Use the
  plain `docker compose build` for every rebuild that is not specifically proving a from-scratch
  build.

BuildKit must be the builder for the cache mount to work; Docker Desktop and Compose v2 use it by
default, and `# syntax=docker/dockerfile:1.7` at the top of `Dockerfile.service` pins the frontend
that understands `--mount=type=cache`. The images are identical whichever way they are built.

Each service listens on its inspection port inside the container (`auth-service` 8001,
`incident-service` 8002, `asset-service` 8003, `soc-service` 8004), published only to `127.0.0.1`, and advertises itself
to Consul under its Compose service name so the health check and Kong both resolve it.

## Containers

| Container | Image | Port | Notes |
|-----------|-------|------|-------|
| `kong` | kong:3.7 | 8000 proxy, 8081 admin | DB-less, mounts `gateway/kong.yml` read-only. Admin moved off Kong's default 8001 because `auth-service` owns that port for direct inspection |
| `consul` | hashicorp/consul | 8500 | UI enabled |
| `auth-service` | built | 8001 | Own database, own image |
| `incident-service` | built | 8002 | Own database, own image |
| `asset-service` | built | 8003 | Own database, own image |
| `soc-service` | built | 8004 | Own database, own image. No other container waits for it, so the business services work while it is down |
| `auth-db`, `incident-db`, `asset-db`, `soc-db` | postgres:16 | internal | Separate containers — see the note below |
| `prometheus` | prom/prometheus | 9090 | Mounts the scrape config |
| `grafana` | grafana/grafana | 3901 host -> 3000 container | Provisioned datasource and dashboard. Host port moved off the 3000/3001 range some Windows installs reserve for Hyper-V (see `netsh interface ipv4 show excludedportrange`) |
| `neo4j` | neo4j:5.22 | 7474 HTTP, 7687 Bolt | Health-checked over HTTP (`wget` against `:7474/`), not `cypher-shell` — its JVM start-up can alone exceed a short probe timeout on a loaded host |

**Why a database container for each service.** Three containers costs about
70 MB more than one container holding three databases, on a stack that runs roughly 1 GB either way,
so the resource argument does not decide it. What decides it is evidence: anyone reading
`docker compose ps` sees the separation without being asked to take it on faith, and stopping
`asset-db` while the other two services keep serving is positive proof of the independent
deployment and fault isolation the non-functional requirements ask for. One shared container would
take all three services down in that same test.

## Integration

Reads `gateway/kong.yml`, `registry/consul-config.json` and `observability/`. Builds the four
services from their folders with `libs/` copied in. No host-specific paths, so a clean checkout on
another machine behaves identically.

Done when: `docker compose build --no-cache` then `docker compose up -d` reaches all-healthy from a
clean checkout, and `docker compose ps` shows each service as its own container.
