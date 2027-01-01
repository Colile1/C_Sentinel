# observability/

Logs, metrics and health — the data the system produces about itself. It covers the system's
observability requirements, and it is the raw material the SOC layer consumes.

These are supporting patterns, separate from the two architectural patterns described in
`docs/patterns.md`.

## Subfolders

| Folder | Purpose |
|--------|---------|
| `prometheus/` | `prometheus.yml` — scrape configuration targeting the `/metrics` endpoint of all four services and the gateway |
| `grafana/` | `datasource.yml` provisioning Prometheus, and `dashboards/sentinel.json` — request rate, error rate, latency, authentication failures, incidents created |
| `logging/` | `README.md` explaining the centralised logging approach, plus `log_query_examples.md` — ready-to-run commands that show correlated events |

## The centralised logging approach

Every service writes newline-delimited JSON to stdout through `libs/common/logging.py`. Docker
collects stdout, so `docker compose logs` is already a central view across all services with no
extra infrastructure. Because every line carries `correlationId`, one workflow is retrievable
across three services with a single grep — and because every security-relevant line is a
`SecurityEvent`, the same stream is machine-readable input for Phase 2's collector.

Each service also sends its events to `soc-service`, which keeps them in a database and runs the rules
over them. The log stays the complete record: an event `soc-service` never received is still there.

The specification lists Seq, ELK and Loki as options. Docker logs is explicitly acceptable, and it
has the advantage of being demonstrable in one command rather than needing a second stack to be
kept healthy. The report states this choice and its trade-off rather than implying an
aggregation tool is present.

## Metrics that matter

The specification names the useful ones and they map directly onto Phase 2's detection rules:
request count, failed request count, response time, records created, and authentication failures.
The Grafana dashboard shows exactly these five, because a dashboard of things nobody asked for is
harder to explain in a ten-minute demo than one that answers the brief line by line.

## Integration

Prometheus scrapes the services; nothing in the services depends on Prometheus being up. Grafana
reads Prometheus only. `soc/collector --docker` reads the same log stream Docker already collects. Two
counters show whether events reach `soc-service`: `sentinel_events_sent_total` and
`sentinel_events_dropped_total`.

Done when: all Prometheus targets are UP, the dashboard renders live data from a demo run, and one
`docker compose logs | grep <correlation-id>` returns the events from all three services.
