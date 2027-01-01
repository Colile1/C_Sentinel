# services/

Three independently deployable domain services, and `soc-service`, which watches them. Each has its own folder, its own Dockerfile, its
own database, and its own README specifying the files inside it.

The project specification fixes the three domain services. `soc-service` is not one of them: nothing
in the business workflow calls it or waits for it, and the other three work the same while it is down.

| Service | Port (direct) | Owns | Calls |
|---------|---------------|------|-------|
| `auth-service` | 8001 | Users, credentials, roles, JWT issuance | Nothing |
| `incident-service` | 8002 | Incidents, severity, status | `asset-service`, through `ResilientClient` only |
| `asset-service` | 8003 | Assets, criticality, ownership | Nothing |
| `soc-service` | 8004 | Security events and alerts | Neo4j and Consul, in the background |

The direct ports exist for inspection during development and for the demo's contrast shot. Clients
use the gateway on port 8000 and nothing else. `soc-service` has no gateway route: only the
operator's tools on this machine read it.

## The shape every service follows

Each service repeats the same internal layering, so a reader who understands one understands them
all:

```
app/
  main.py          thin wiring: create the app, install middleware, mount routers, register
  routers/         HTTP only — parse, delegate, return. No business logic.
  services/        business logic. Pure where possible; no FastAPI imports.
  repositories/    persistence. SQLAlchemy only lives here.
  models.py        SQLAlchemy tables
  database.py      this service's database, built from `common.database`
  migrations/      one numbered file per change to the tables, applied at start-up
  schemas.py       Pydantic request and response models
tests/             unit tests for services/ and repositories/, runnable without containers
```

`app/` and `tests/` are specified by their service's README rather than carrying their own.

`tests/` deliberately has no `__init__.py`. All the services name that folder the same thing, so
under pytest's default import mode the second one collides with the first; the suite runs with
`--import-mode=importlib` instead, which resolves each module by path. One consequence: a test
module cannot import from its own `conftest.py`, so shared helpers are exposed as fixtures.

## The rule that must never be broken

No service may read another service's database. Cross-service data travels over HTTP through the
gateway or through `ResilientClient`. This is the Database-per-Service pattern, and a single cross-schema
query would break it.
