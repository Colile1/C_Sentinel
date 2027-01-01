"""
run_tests.py - every unit suite, one process each, one exit code.

All three services call their package `app`, so a single pytest process that
collects two of them imports the wrong one and fails. Each suite therefore runs
in its own process, several at a time.

    python scripts/run_tests.py              # every suite
    python scripts/run_tests.py soc graph    # just these
    python scripts/run_tests.py --jobs 2     # fewer at once, on a busy machine

The integration tests need the running stack and are separate:
    python -m pytest tests/integration

Author: Colile
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

SUITES: dict[str, tuple[str, ...]] = {
    "common": ("libs", "tests/contract", "scripts/tests"),
    "auth": ("services/auth-service",),
    "incident": ("services/incident-service",),
    "asset": ("services/asset-service",),
    "soc-service": ("services/soc-service",),
    "soc": ("soc",),
    # One suite, because their live tests clear and reload the same graph.
    "graph": ("kg", "rag"),
    "console": ("console",),
}

# More at once than this makes a laptop unusable and gains nothing.
_MAX_PARALLEL = 4


def _run_suite(name: str) -> tuple[str, int, float, str]:
    """
    Purpose: run one suite to completion.
    Inputs:  name - a key of `SUITES`.
    Output:  (name, exit code, seconds, everything pytest printed).
    """
    started = time.monotonic()
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *SUITES[name]],
        cwd=PROJECT_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return name, done.returncode, time.monotonic() - started, done.stdout


def _parse(argv: list[str]) -> argparse.Namespace:
    """Purpose: read the command line. Inputs: argv. Output: the namespace."""
    parser = argparse.ArgumentParser(description="Run the unit suites.")
    parser.add_argument("suites", nargs="*", metavar="suite", help=", ".join(SUITES))
    parser.add_argument("--jobs", type=int, default=_MAX_PARALLEL, help="suites at once")
    args = parser.parse_args(argv)
    unknown = sorted(set(args.suites) - set(SUITES))
    if unknown or args.jobs < 1:
        parser.error(f"unknown suite: {', '.join(unknown)}" if unknown else "--jobs must be 1 or more")
    return args


def main(argv: list[str]) -> int:
    """
    Purpose: run the chosen suites and report each as it finishes.
    Inputs:  argv - suite names, all when none are given, and --jobs.
    Output:  0 when every suite passed, 1 otherwise. A failing suite's full
             output is printed; a passing one gets a single line.
    """
    args = _parse(argv)
    names = args.suites or list(SUITES)
    failed = []
    workers = min(args.jobs, os.cpu_count() or 1)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for future in as_completed(pool.submit(_run_suite, name) for name in names):
            name, code, seconds, output = future.result()
            summary = output.strip().splitlines()[-1] if output.strip() else "no output"
            print(f"{name}: {'passed' if code == 0 else 'FAILED'} in {seconds:.0f}s ({summary})", flush=True)
            if code != 0:
                failed.append(name)
                print(output, flush=True)
    print(f"Suites passed: {len(names) - len(failed)} of {len(names)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
