"""
test_migrations.py - incident-service's migrations build exactly its models' tables.

Author: Colile
"""

from __future__ import annotations

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from app import database
from app.models import Base
from common.database import migrate


def test_migrations_match_the_models(tmp_path):
    """Purpose: a model changed without a migration must fail here.
    Inputs: tmp_path. Output: assertions."""
    engine = create_engine(f"sqlite:///{tmp_path / 'service.db'}")
    migrate(engine, Base.metadata, database.MIGRATIONS)
    with engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    engine.dispose()
