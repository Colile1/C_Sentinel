"""
env.py - the Alembic environment all services share.

Alembic runs this file itself, by name. The connection is handed over by
`common.database.migrate`, so no connection string is ever written here.

Author: Colile
"""

from alembic import context

context.configure(connection=context.config.attributes["connection"])

with context.begin_transaction():
    context.run_migrations()
