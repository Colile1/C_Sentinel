"""
shell.py - where things are, and how the stack scripts run other programs.

Standard library only: `setup` runs before anything has been installed.

Author: Colile
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / "deploy" / ".env"
ENV_EXAMPLE = PROJECT_ROOT / "deploy" / ".env.example"
VENV_DIR = PROJECT_ROOT / ".venv"
VENV_PYTHON = VENV_DIR / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
COMPOSE = (
    "docker", "compose", "--env-file", str(ENV_FILE),
    "-f", str(PROJECT_ROOT / "deploy" / "docker-compose.yml"),
)


def fail(message: str) -> None:
    """Purpose: stop with a message a person can act on. Inputs: message.
    Output: never returns; the exit code is 1."""
    raise SystemExit(f"Error: {message}")


def run(command: list[str], *, quiet: bool = False) -> int:
    """
    Purpose: run one program from the project root.
    Inputs:  command - the argv. quiet - hide what it prints.
    Output:  its exit code.
    """
    sink = subprocess.DEVNULL if quiet else None
    return subprocess.run(command, cwd=PROJECT_ROOT, stdout=sink, stderr=sink).returncode


def compose(*arguments: str, quiet: bool = False) -> int:
    """Purpose: run docker compose on this project. Inputs: its arguments.
    Output: its exit code."""
    return run([*COMPOSE, *arguments], quiet=quiet)


def require_docker() -> None:
    """
    Purpose: make sure Docker is installed and running. Docker Desktop does not
             always put its command on PATH, so its usual folder is tried too.
    Inputs:  none.
    Output:  None; stops with a message when Docker cannot be used.
    """
    desktop = Path(os.environ.get("ProgramFiles", "")) / "Docker/Docker/resources/bin"
    if shutil.which("docker") is None and desktop.is_dir():
        os.environ["PATH"] = f"{desktop}{os.pathsep}{os.environ['PATH']}"
    if shutil.which("docker") is None:
        fail("Docker was not found. Install Docker Desktop, or Docker Engine on Linux.")
    if run(["docker", "info"], quiet=True) != 0:
        fail("Docker is installed but not running. Start it and try again.")


def read_env() -> dict[str, str]:
    """Purpose: the values in deploy/.env. Inputs: none.
    Output: {name: value}, comments and blanks skipped."""
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {name.strip(): value.strip() for name, value in pairs}


def print_logins() -> None:
    """Purpose: show the logins this install generated. Inputs: none.
    Output: None; writes to stdout."""
    values = read_env()
    print("\nLogins for this install, from deploy/.env")
    print(f"  Admin username: {values.get('BOOTSTRAP_ADMIN_USERNAME', 'admin')}")
    print(f"  Admin password: {values.get('BOOTSTRAP_ADMIN_PASSWORD')}")
    print(f"  Grafana password: {values.get('GRAFANA_ADMIN_PASSWORD')} (user: admin)")
    print(f"  Neo4j password: {values.get('NEO4J_PASSWORD')} (user: neo4j)")
