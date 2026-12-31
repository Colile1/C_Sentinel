"""
database.py - incident-service's own database, `incident_db`.

This service holds this one connection string and never another service's. The
shared code is in `common.database`; the tables and migrations are its own.

Author: Colile
"""

from __future__ import annotations

from pathlib import Path

from common.database import ServiceDatabase

from app.models import Base

SERVICE_NAME = "incident-service"

MIGRATIONS = Path(__file__).resolve().parent / "migrations"

_database = ServiceDatabase(SERVICE_NAME, Base.metadata, MIGRATIONS)

get_session = _database.session
get_session_factory = _database.session_factory
init_database = _database.prepare
database_reachable = _database.reachable
