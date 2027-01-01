"""
0001_assets.py - the systems an incident can be raised against.

Author: Colile
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    """Purpose: create the table. Inputs: none. Output: None."""
    op.create_table(
        "assets",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("asset_type", sa.String(64), nullable=False),
        sa.Column("criticality", sa.String(16), nullable=False),
        sa.Column("owner", sa.String(128), nullable=False),
        sa.Column("location", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_assets_name", "assets", ["name"], unique=True)


def downgrade() -> None:
    """Purpose: remove the table. Inputs: none. Output: None."""
    op.drop_table("assets")
