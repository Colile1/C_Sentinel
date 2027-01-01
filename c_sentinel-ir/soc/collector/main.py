"""
main.py - the collector entry point: stream, validate, store, summarise.

Reads the Phase 1 event stream, builds an `EventStore` from it, and prints a
`Description: value` summary. No detection logic lives here - that is step 15.

Sources:
  (default)          the newest events soc-service has stored, which already
                     include failing health checks
  --file PATH        read newline-JSON from a file (used by the offline
                     evidence capture and by tests)
  --stdin            read `sys.stdin`
  --docker           read `docker compose logs`, for when soc-service was not
                     running. Also asks Consul which health checks are critical
                     (`soc/collector/health.py`); `--no-health` skips that.

Author: Colile
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Iterator

from common.errors import SentinelError
from soc.collector.health import health_events
from soc.collector.reader import stream_events
from soc.collector.soc_service import SocServiceClient
from soc.collector.store import EventStore

# The compose file, relative to the repository's c_sentinel-ir/ folder.
_COMPOSE_FILE = Path("deploy") / "docker-compose.yml"
_DOCKER_LOGS_COMMAND = [
    "docker",
    "compose",
    "-f",
    str(_COMPOSE_FILE),
    "logs",
    "--no-color",
    "--no-log-prefix",
]


def _lines_from_file(path: Path) -> Iterator[str]:
    """
    Purpose: yield each line of a log file.
    Inputs:  path - the file to read.
    Output:  an iterator of strings.
    """
    with path.open(encoding="utf-8") as handle:
        yield from handle


def _lines_from_docker() -> Iterator[str]:
    """
    Purpose: yield each line of `docker compose logs` for the running stack.
    Inputs:  none; runs the compose command in a subprocess.
    Output:  an iterator of strings.
    Raises:  `RuntimeError` if the command is missing or exits non-zero.
    """
    try:
        completed = subprocess.run(
            _DOCKER_LOGS_COMMAND,
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "docker not found on PATH; use --file or --stdin instead"
        ) from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"`docker compose logs` failed ({exc.returncode}): {exc.stderr.strip()}"
        ) from exc
    yield from completed.stdout.splitlines()


def select_source(args: argparse.Namespace) -> Iterator[str]:
    """
    Purpose: pick the line source from the parsed arguments. Public because
             `soc.rules.main` takes the same `--file` / `--stdin` / docker
             options and must resolve them identically.
    Inputs:  args - the parsed command line. Not for the soc-service source,
             which has events rather than lines.
    Output:  an iterator of raw log lines.
    """
    if args.file is not None:
        return _lines_from_file(args.file)
    if args.stdin:
        return iter(sys.stdin)
    return _lines_from_docker()


def add_source_arguments(parser: argparse.ArgumentParser) -> None:
    """
    Purpose: the source options every tool that reads events offers.
    Inputs:  parser - the tool's own parser.
    Output:  None; the options are added to it.
    """
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--file", type=Path, default=None,
                        help="read newline-JSON events from this file instead of soc-service")
    source.add_argument("--stdin", action="store_true", help="read events from standard input")
    source.add_argument("--docker", action="store_true", help="read events from docker compose logs")
    parser.add_argument("--no-health", action="store_true",
                        help="with --docker, do not add Consul health-check failures")


def reads_soc_service(args: argparse.Namespace) -> bool:
    """Purpose: whether these arguments mean the running soc-service.
    Inputs: args. Output: True when no other source was named."""
    return args.file is None and not args.stdin and not args.docker


def _print_summary(store: EventStore) -> None:
    """
    Purpose: report what was collected, in the project's `Description: value`
             output style.
    Inputs:  store - the populated event store.
    Output:  None; writes to stdout.
    """
    events = store.all_events()
    services = sorted({event.service_name for event in events})
    correlations = sorted({event.correlation_id for event in events})
    event_types = sorted({event.event_type.value for event in events})
    print(f"Events collected: {len(events)}")
    print(f"Distinct services: {len(services)} ({', '.join(services) or 'none'})")
    print(f"Distinct correlation IDs: {len(correlations)}")
    print(f"Event types seen: {', '.join(event_types) or 'none'}")


def build_store(lines: Iterator[str]) -> EventStore:
    """
    Purpose: the collector proper - stream the lines through the reader and
             append every event to a fresh store.
    Inputs:  lines - an iterator of raw log lines.
    Output:  a populated `EventStore`.
    Raises:  `MalformedEventError` from the reader on a bad event line.
    """
    store = EventStore()
    store.extend(stream_events(lines))
    return store


def collect(args: argparse.Namespace) -> EventStore:
    """
    Purpose: build the store from the chosen source. Shared by the collector,
             the rule runner and the graph loader so all three see the same
             events.
    Inputs:  args - parsed arguments, as `add_source_arguments` defines them.
    Output:  a populated `EventStore`.
    Raises:  `RuntimeError` when the source cannot be read.
    """
    if reads_soc_service(args):
        store = EventStore()
        try:
            store.extend(SocServiceClient().events())
        except SentinelError as exc:
            raise RuntimeError(exc.message) from exc
        return store
    store = build_store(select_source(args))
    if args.docker and not args.no_health:
        try:
            store.extend(health_events())
        except Exception as exc:  # noqa: BLE001 - health is additive, never fatal
            print(f"Health source skipped: {exc}", file=sys.stderr)
    return store


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    """
    Purpose: define and parse the command line.
    Inputs:  argv - the argument list, or None for `sys.argv`.
    Output:  the parsed namespace.
    """
    parser = argparse.ArgumentParser(
        prog="soc.collector.main",
        description="Collect Phase 1 security events into a queryable store.",
    )
    add_source_arguments(parser)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """
    Purpose: wire the entry point together.
    Inputs:  argv - the argument list, or None for `sys.argv`.
    Output:  a process exit code: 0 on success, 1 on a collection failure.
    """
    args = _parse_args(argv)
    try:
        store = collect(args)
    except (RuntimeError, OSError) as exc:
        print(f"Collection failed: {exc}", file=sys.stderr)
        return 1
    _print_summary(store)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
