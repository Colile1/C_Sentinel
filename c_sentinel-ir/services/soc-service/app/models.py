"""
models.py - soc-service's tables: events, alerts, and what was refused.

Author: Colile
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# SQLite, which the tests use, only numbers rows by itself in an INTEGER column.
_RowId = BigInteger().with_variant(Integer, "sqlite")


class Base(DeclarativeBase):
    """The declarative base for every table in soc_db."""


def utc_now() -> datetime:
    """Purpose: a timezone-aware stamp. Inputs: none. Output: UTC now."""
    return datetime.now(timezone.utc)


class EventRecord(Base):
    """
    Purpose: one received security event. `payload` is the event exactly as
             published; the other columns repeat what is searched on.
    Inputs:  the columns below. `awaiting_detection` and `awaiting_graph` say
             which background jobs have still to read it.
    Output:  a persisted row.
    """

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(_RowId, primary_key=True)
    event_id: Mapped[str] = mapped_column(String(16), unique=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    service_name: Mapped[str] = mapped_column(String(32))
    event_type: Mapped[str] = mapped_column(String(32), index=True)
    user_id: Mapped[str | None] = mapped_column(Text)
    correlation_id: Mapped[str] = mapped_column(Text, index=True)
    affected_entity: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    awaiting_detection: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    awaiting_graph: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class AlertRecord(Base):
    """
    Purpose: one alert, updated while the attack behind it goes on.
    Inputs:  the columns below. `peak_events` is the size of the largest firing,
             which is the one the description tells of. `revision` rises with
             every change and `graph_revision` is the one the graph last got.
    Output:  a persisted row.
    """

    __tablename__ = "alerts"

    alert_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    rule_name: Mapped[str] = mapped_column(String(64), index=True)
    subject: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), index=True)
    description: Mapped[str] = mapped_column(Text)
    affected_service: Mapped[str | None] = mapped_column(String(32))
    affected_user: Mapped[str | None] = mapped_column(Text)
    affected_entity: Mapped[str | None] = mapped_column(Text)
    recommended_action: Mapped[str] = mapped_column(Text)
    raised_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    peak_events: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    graph_revision: Mapped[int] = mapped_column(Integer, default=0)


class AlertEvent(Base):
    """The evidence: which events an alert cites."""

    __tablename__ = "alert_events"

    alert_id: Mapped[str] = mapped_column(ForeignKey("alerts.alert_id"), primary_key=True)
    event_id: Mapped[str] = mapped_column(
        ForeignKey("events.event_id"), primary_key=True, index=True
    )


class RejectedEvent(Base):
    """Something sent as an event that does not follow the schema, and why."""

    __tablename__ = "rejected_events"

    id: Mapped[int] = mapped_column(_RowId, primary_key=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    reason: Mapped[str] = mapped_column(Text)
    raw: Mapped[str] = mapped_column(Text)
