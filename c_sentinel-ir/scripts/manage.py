"""
manage.py - set up, start and stop Sentinel-IR. Works on Windows, macOS, Linux.

    python scripts/manage.py setup              # once, after cloning
    python scripts/manage.py start              # start, check, seed, load graph
    python scripts/manage.py start --workflow   # and run the demo workflow
    python scripts/manage.py start --fresh      # and rebuild the images first
    python scripts/manage.py logins             # show this install's logins
    python scripts/manage.py stop               # stop, keep the data
    python scripts/manage.py stop --wipe        # stop and delete the data

setup.bat, start.bat and stop.bat call this. `--quiet` leaves the logins out of
the output, which is what an automated run wants.

Author: Colile
"""

from __future__ import annotations

import argparse
import sys

from stack.install import add_missing_secrets, create_env_file, install_packages
from stack.launch import start
from stack.shell import ENV_FILE, VENV_PYTHON, compose, fail, print_logins, require_docker

_ADDRESSES = """
Sentinel-IR is running
  Gateway: http://localhost:8000/api/v1
  Consul: http://localhost:8500
  Grafana: http://localhost:3901
  Prometheus: http://localhost:9090
  Neo4j: http://localhost:7474
  Console: run  python -m console.main  then open http://127.0.0.1:8010"""


def _parse(argv: list[str]) -> argparse.Namespace:
    """Purpose: read the command line. Inputs: argv. Output: the namespace."""
    parser = argparse.ArgumentParser(description="Set up, start and stop Sentinel-IR.")
    parser.add_argument("--quiet", action="store_true", help="do not print the logins")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="install packages and create deploy/.env")
    starting = commands.add_parser("start", help="start the stack and load the demo data")
    starting.add_argument("--workflow", "--seed", action="store_true")
    starting.add_argument("--fresh", action="store_true")
    commands.add_parser("logins", help="show the logins of this install")
    stopping = commands.add_parser("stop", help="stop the stack")
    stopping.add_argument("--wipe", action="store_true", help="also delete the databases")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    """Purpose: run one command. Inputs: argv. Output: 0 on success, 1 when a
    data step had a problem; a fatal problem exits with its own message."""
    # The steps print from their own processes; keep the headings in order.
    sys.stdout.reconfigure(line_buffering=True)
    args = _parse(argv)
    if args.command == "logins":
        if not ENV_FILE.is_file():
            fail("run  python scripts/manage.py setup  first.")
        print_logins()
        return 0
    require_docker()
    if args.command == "stop":
        return compose("down", *(["-v"] if args.wipe else []))
    ok = True
    if args.command == "setup":
        install_packages()
        create_env_file()
        print("\nSetup is complete. Next: python scripts/manage.py start")
    else:
        if not ENV_FILE.is_file() or not VENV_PYTHON.is_file():
            fail("run  python scripts/manage.py setup  first.")
        add_missing_secrets()
        ok = start(fresh=args.fresh, workflow=args.workflow)
        print(_ADDRESSES)
    if not args.quiet:
        print_logins()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
