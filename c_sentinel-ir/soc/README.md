# soc/ — **Phase 2**

The Security Operations Centre layer: collect the events Phase 1 already emits, detect suspicious
patterns in them, and raise alerts.

This folder holds the logic. `services/soc-service/` runs it without being asked: it stores the events,
runs these rules every few seconds and keeps the alerts. The command-line tools here read from it, or
from a saved file.

## Subfolders

| Folder | Purpose |
|--------|---------|
| `collector/` | Reads the event stream and stores it queryably |
| `rules/` | The detection rules, one file per rule |
| `alert_service/` | The alert model, store and API. Underscore, not hyphen — `soc` is one importable package (D-28) |

## The required event sources

The specification names four, and all four already exist in Phase 1: the API Gateway (Kong's log
plugin), the auth service, at least two domain services, and container health information from
Consul and the `/health` endpoints.

## Dependency direction

`soc` imports `libs/common` for the event schema and nothing else. The three domain
services never import `soc`; `soc-service` does. Events flow one way: services emit, this side consumes.

Done when: a scripted attack produces events from all four sources, three rules fire on it, and each
firing creates an alert in the specification's schema.
