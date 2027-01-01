"""
0001_events_and_alerts.py - received events, refused ones, and alerts.

Author: Colile
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None

_ROW_ID = sa.BigInteger().with_variant(sa.Integer, "sqlite")
_TIME = sa.DateTime(timezone=True)


def upgrade() -> None:
    """Purpose: create the tables. Inputs: none. Output: None."""
    op.create_table(
        "events",
        sa.Column("id", _ROW_ID, primary_key=True),
        sa.Column("event_id", sa.String(16), nullable=False, unique=True),
        sa.Column("occurred_at", _TIME, nullable=False, index=True),
        sa.Column("received_at", _TIME, nullable=False),
        sa.Column("service_name", sa.String(32), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False, index=True),
        sa.Column("user_id", sa.Text),
        sa.Column("correlation_id", sa.Text, nullable=False, index=True),
        sa.Column("affected_entity", sa.Text),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("awaiting_detection", sa.Boolean, nullable=False, index=True),
        sa.Column("awaiting_graph", sa.Boolean, nullable=False, index=True),
    )
    op.create_table(
        "alerts",
        sa.Column("alert_id", sa.String(16), primary_key=True),
        sa.Column("rule_name", sa.String(64), nullable=False, index=True),
        sa.Column("subject", sa.Text, nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, index=True),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("affected_service", sa.String(32)),
        sa.Column("affected_user", sa.Text),
        sa.Column("affected_entity", sa.Text),
        sa.Column("recommended_action", sa.Text, nullable=False),
        sa.Column("raised_at", _TIME, nullable=False, index=True),
        sa.Column("closed_at", _TIME),
        sa.Column("peak_events", sa.Integer, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("graph_revision", sa.Integer, nullable=False),
    )
    op.create_table(
        "alert_events",
        sa.Column("alert_id", sa.String(16), sa.ForeignKey("alerts.alert_id"), primary_key=True),
        sa.Column(
            "event_id", sa.String(16), sa.ForeignKey("events.event_id"), primary_key=True, index=True
        ),
    )
    op.create_table(
        "rejected_events",
        sa.Column("id", _ROW_ID, primary_key=True),
        sa.Column("received_at", _TIME, nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("raw", sa.Text, nullable=False),
    )


def downgrade() -> None:
    """Purpose: remove the tables. Inputs: none. Output: None."""
    for table in ("rejected_events", "alert_events", "alerts", "events"):
        op.drop_table(table)
