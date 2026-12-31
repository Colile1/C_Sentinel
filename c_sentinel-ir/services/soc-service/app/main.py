"""
main.py - soc-service entry point.

Receives every service's security events, runs the detection rules over them
and keeps the knowledge graph up to date, with nobody asking it to. The rules,
the alert routes and the graph writes are the ones in soc/ and kg/, so this
service and the offline tools always agree.

Run locally with:
    uvicorn app.main:app --port 8004
from services/soc-service/, with this service's environment set.

Author: Colile
"""

from __future__ import annotations

from fastapi import Depends

from common.service import create_service_app
from soc.alert_service.dependencies import get_alert_store
from soc.alert_service.router import router as alert_router

from app.database import SERVICE_NAME, database_reachable, get_session_factory, init_database
from app.routers.dependencies import get_alert_repository, guard_alerts
from app.routers.event_router import router as event_router
from app.services.background import Background
from app.settings import SocSettings

_background = Background(get_session_factory, SocSettings())


def _start() -> None:
    """Purpose: tables first, then the jobs that use them. Inputs: none.
    Output: None."""
    init_database()
    _background.start()


app = create_service_app(
    SERVICE_NAME,
    check_database=database_reachable,
    on_startup=_start,
    on_shutdown=_background.stop,
    emits_events=False,
)
app.include_router(event_router)
app.include_router(alert_router, dependencies=[Depends(guard_alerts)])
app.dependency_overrides[get_alert_store] = get_alert_repository
