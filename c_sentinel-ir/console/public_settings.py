"""
public_settings.py - refuse to start in a configuration that is not safe.

Two mistakes are caught before anything listens: putting the local console,
which can run scripts and stop containers, on an address others can reach; and
putting the public one online with a password from the example files.

Author: Colile
"""

from __future__ import annotations

from collections.abc import Mapping

from common.errors import ConfigurationError

_LOOPBACK = ("127.0.0.1", "localhost", "::1")
_REQUIRED = ("NEO4J_URI", "NEO4J_PASSWORD")
_KNOWN_PASSWORDS = {"sentinel-graph", "neo4j", "password", "changeme"}


def check_startup(environment: Mapping[str, str], *, public_mode: bool, host: str) -> None:
    """
    Purpose: stop an unsafe start.
    Inputs:  environment - the process environment. public_mode - whether the
             safe set of routes is being served. host - the address to bind.
    Output:  None.
    Raises:  `ConfigurationError` saying what to change.
    """
    if not public_mode:
        if host not in _LOOPBACK:
            raise ConfigurationError(
                f"CONSOLE_HOST is {host}, but this console can run scripts and stop "
                "containers. Set PUBLIC_MODE=true, or keep it on 127.0.0.1."
            )
        return
    missing = [name for name in _REQUIRED if not environment.get(name, "").strip()]
    if missing:
        raise ConfigurationError(f"PUBLIC_MODE needs {', '.join(missing)} to be set.")
    password = environment["NEO4J_PASSWORD"]
    if password.lower() in _KNOWN_PASSWORDS or password.startswith("CHANGE_ME"):
        raise ConfigurationError(
            "NEO4J_PASSWORD is a published default. Set the database's real password."
        )
