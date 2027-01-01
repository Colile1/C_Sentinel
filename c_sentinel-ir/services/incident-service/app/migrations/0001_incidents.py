"""
0001_incidents.py - the reported incidents.

Author: Colile
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    """Purpose: create the table. Inputs: none. Output: None."""
    op.create_table(
        "incidents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.String(2000), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reported_by", sa.String(64), nullable=False),
        sa.Column("asset_id", sa.Integer, nullable=False),
        sa.Column("asset_name_snapshot", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    """Purpose: remove the table. Inputs: none. Output: None."""
    op.drop_table("incidents")
