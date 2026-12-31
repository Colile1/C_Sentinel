"""
database.py - the database wiring every service shares.

Each service holds exactly one connection string, its own, and never another
service's - the Database-per-Service pattern. What they share is this code, not
a database: a service builds one `ServiceDatabase` from its own name, tables
and migrations.

The engine is created on first use, so a process can start and answer
/health/live before its database is up.

Author: Colile
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from functools import cached_property
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from common.config import get_settings

_logger = logging.getLogger(__name__)

# Consul polls /health every 10s; a check that blocks on a dead database for the
# driver's default timeout would pile requests up. Fail fast instead.
_CONNECT_TIMEOUT_SECONDS = 3

_ALEMBIC_ENVIRONMENT = Path(__file__).resolve().parent / "migrations"
_VERSION_TABLE = "alembic_version"
_BASELINE_REVISION = "0001"


def _connect_args(database_url: str) -> dict[str, object]:
    """
    Purpose: the driver-specific connection arguments. `connect_timeout` is a
             libpq keyword; SQLite's driver, which the unit tests use, rejects it.
    Inputs:  database_url - the connection string.
    Output:  the kwargs for `create_engine(connect_args=...)`.
    """
    if database_url.startswith("sqlite"):
        return {"check_same_thread": False}
    return {"connect_timeout": _CONNECT_TIMEOUT_SECONDS}


def _alembic_config(migrations: Path) -> Config:
    """
    Purpose: point Alembic at the shared environment and one service's files.
    Inputs:  migrations - the folder holding that service's numbered revisions.
    Output:  an Alembic `Config`.
    """
    config = Config()
    config.set_main_option("path_separator", "os")
    for option, path in (
        ("script_location", _ALEMBIC_ENVIRONMENT),
        ("version_locations", migrations),
    ):
        config.set_main_option(option, str(path).replace("%", "%%"))
    return config


def migrate(engine: Engine, metadata: MetaData, migrations: Path) -> None:
    """
    Purpose: bring a database to the newest version of its tables.
    Inputs:  engine - the database. metadata - the service's tables.
             migrations - its numbered revisions.
    Output:  None. A database whose tables were created before migrations
             existed already has the shape of revision 0001, so it is marked as
             that version and its rows are kept.
    """
    config = _alembic_config(migrations)
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        existing = set(inspect(connection).get_table_names())
        if _VERSION_TABLE not in existing and existing & set(metadata.tables):
            command.stamp(config, _BASELINE_REVISION)
        command.upgrade(config, "head")


class ServiceDatabase:
    """
    Purpose: one service's engine, sessions, migrations and health probe.
    Inputs:  service_name - whose settings hold the connection string.
             metadata - the service's tables. migrations - its revisions.
    Output:  an object whose methods the service's app/database.py exposes.
    """

    def __init__(self, service_name: str, metadata: MetaData, migrations: Path) -> None:
        self._service_name = service_name
        self._metadata = metadata
        self._migrations = migrations

    @cached_property
    def engine(self) -> Engine:
        """
        Purpose: the single engine for this service's database.
        Inputs:  none; the connection string comes from the service's settings.
        Output:  an Engine. `pool_pre_ping` drops connections the database
                 closed underneath us rather than handing them out dead.
        """
        url = get_settings(self._service_name).database_url
        return create_engine(url, pool_pre_ping=True, connect_args=_connect_args(url))

    @cached_property
    def _factory(self) -> sessionmaker[Session]:
        """Purpose: the process-wide session factory. Inputs: none. Output: it."""
        return sessionmaker(bind=self.engine, expire_on_commit=False)

    def session_factory(self) -> sessionmaker[Session]:
        """Purpose: open sessions outside a request, e.g. at start-up or in a
        background thread. Inputs: none. Output: the session factory."""
        return self._factory

    def session(self) -> Iterator[Session]:
        """
        Purpose: the FastAPI dependency giving one request one session, closed
                 when the request ends whether it succeeded or raised.
        Inputs:  none.
        Output:  yields a `Session`.
        """
        with self._factory() as session:
            yield session

    def prepare(self) -> None:
        """
        Purpose: apply this service's migrations at start-up.
        Inputs:  none.
        Output:  None. A failure is logged and the service still starts, so it
                 can report the real problem through /health rather than
                 crash-looping.
        """
        try:
            migrate(self.engine, self._metadata, self._migrations)
            _logger.info("Database schema ready: %s", self._service_name)
        except Exception as exc:  # noqa: BLE001 - startup must not crash-loop
            _logger.warning("Could not prepare the %s schema: %s", self._service_name, exc)

    def reachable(self) -> bool:
        """
        Purpose: report whether the database answers, for the /health endpoint.
        Inputs:  none.
        Output:  True when `SELECT 1` succeeds; False on any connection or query
                 error, which /health turns into a 503.
        """
        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return True
        except Exception as exc:  # noqa: BLE001 - any failure means "unreachable"
            _logger.warning("The %s database is unreachable: %s", self._service_name, exc)
            return False
