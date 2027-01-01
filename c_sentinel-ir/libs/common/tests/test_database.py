"""
test_database.py - migrations create a new database and keep an old one's rows.

Author: Colile
"""

from __future__ import annotations

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, inspect, text

from common.config import get_settings
from common.database import ServiceDatabase, migrate

_REVISION = '''
import sqlalchemy as sa
from alembic import op
revision = "{number}"
down_revision = {previous}
def upgrade():
    {upgrade}
'''


@pytest.fixture
def metadata():
    """Purpose: one table, as a service's models would declare it.
    Inputs: none. Output: a MetaData."""
    tables = MetaData()
    Table("notes", tables, Column("id", Integer, primary_key=True), Column("body", String(20)))
    return tables


@pytest.fixture
def migrations(tmp_path):
    """Purpose: two revisions: create the table, then add a column.
    Inputs: tmp_path. Output: their folder."""
    folder = tmp_path / "migrations"
    folder.mkdir()
    create = ('op.create_table("notes", sa.Column("id", sa.Integer, primary_key=True), '
              'sa.Column("body", sa.String(20)))')
    add = 'op.add_column("notes", sa.Column("author", sa.String(20)))'
    (folder / "0001_notes.py").write_text(_REVISION.format(number="0001", previous=None, upgrade=create))
    (folder / "0002_author.py").write_text(_REVISION.format(number="0002", previous='"0001"', upgrade=add))
    return folder


@pytest.fixture
def engine(tmp_path):
    """Purpose: an empty database file. Inputs: tmp_path. Output: its engine."""
    created = create_engine(f"sqlite:///{tmp_path / 'service.db'}")
    yield created
    created.dispose()


def _columns(engine):
    """Purpose: the table's column names. Inputs: engine. Output: a set."""
    return {column["name"] for column in inspect(engine).get_columns("notes")}


def test_an_empty_database_gets_every_revision(engine, metadata, migrations):
    """Purpose: first start. Inputs: fixtures. Output: assertions."""
    migrate(engine, metadata, migrations)
    assert _columns(engine) == {"id", "body", "author"}


def test_tables_made_before_migrations_keep_their_rows(engine, metadata, migrations):
    """Purpose: a database from an earlier release is adopted, not rebuilt.
    Inputs: fixtures. Output: assertions."""
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO notes (body) VALUES ('kept')"))
    migrate(engine, metadata, migrations)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT body, author FROM notes")).all() == [("kept", None)]


def test_running_twice_changes_nothing(engine, metadata, migrations):
    """Purpose: every restart runs this. Inputs: fixtures. Output: assertions."""
    migrate(engine, metadata, migrations)
    migrate(engine, metadata, migrations)
    assert _columns(engine) == {"id", "body", "author"}


def test_an_unreachable_database_does_not_stop_the_service(monkeypatch, tmp_path, metadata, migrations):
    """Purpose: start-up survives and health says no. Inputs: fixtures.
    Output: assertions."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'missing' / 'x.db'}")
    monkeypatch.setenv("JWT_SECRET", "test-secret-at-least-16-chars")
    get_settings.cache_clear()
    database = ServiceDatabase("asset-service", metadata, migrations)
    database.prepare()
    assert database.reachable() is False
    get_settings.cache_clear()
