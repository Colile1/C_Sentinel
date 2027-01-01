"""
settings.py - what only soc-service can configure.

The settings every service has are in `common.config`. The graph's address and
password are read by `kg/loader/connection.py`.

Author: Colile
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SocSettings(BaseSettings):
    """
    Purpose: how the background jobs run.
    Inputs:  environment variables with these names.
    Output:  a frozen, validated object.
    """

    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    detection_interval_seconds: float = Field(default=5.0, gt=0)
    graph_interval_seconds: float = Field(default=5.0, gt=0)
    graph_feed_enabled: bool = True
    #: 0 keeps every event.
    event_retention_days: int = Field(default=30, ge=0)
    consul_url: str = "http://consul:8500"
