"""
background.py - the jobs soc-service runs by itself.

They are separate threads so that a slow or missing graph never delays
detection.

Author: Colile
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta

import httpx
from sqlalchemy.orm import Session, sessionmaker

from kg.loader.connection import close_driver, database_name, get_driver
from soc.collector.health import critical_checks

from app.models import utc_now
from app.repositories.event_repository import EventRepository
from app.services.detection_service import detect
from app.services.graph_service import GraphFeed, prepare_graph
from app.services.health_watch import HealthWatch
from app.services.retention import delete_expired
from app.services.worker import Worker
from app.settings import SocSettings

_logger = logging.getLogger(__name__)

_RETENTION_INTERVAL_SECONDS = 3600.0


def detection_job(sessions: Callable[[], sessionmaker[Session]], watch: HealthWatch) -> bool:
    """Purpose: add failing health checks to the events, then run the rules.
    Inputs: sessions, watch. Output: whether more events are waiting."""
    try:
        failing = watch.poll()
    except httpx.HTTPError as exc:
        _logger.debug("Consul was not read: %s", exc)
        failing = []
    with sessions()() as session:
        EventRepository(session).add(failing)
        return detect(session)


def retention_job(sessions: Callable[[], sessionmaker[Session]], settings: SocSettings) -> bool:
    """Purpose: delete a batch of events past their age, in the graph too when
    it is fed. Inputs: sessions, settings. Output: whether more are waiting."""
    before = utc_now() - timedelta(days=settings.event_retention_days)
    with sessions()() as session:
        if not settings.graph_feed_enabled:
            return delete_expired(session, before, None)
        with get_driver().session(database=database_name()) as graph:
            return delete_expired(session, before, graph)


class GraphJob:
    """
    Purpose: feed the graph, preparing it first whenever that is not known to
             have been done.
    Inputs:  sessions - opens database sessions.
    Output:  a callable for `Worker`.
    """

    def __init__(self, sessions: Callable[[], sessionmaker[Session]]) -> None:
        self._sessions = sessions
        self._prepared = False

    def __call__(self) -> bool:
        """Purpose: one run. Inputs: none. Output: whether more is waiting."""
        with get_driver().session(database=database_name()) as graph:
            if not self._prepared:
                prepare_graph(graph)
                self._prepared = True
            with self._sessions()() as session:
                return GraphFeed(session).load(graph)


class Background:
    """
    Purpose: start and stop the jobs with the service.
    Inputs:  sessions - opens database sessions. settings - intervals and
             addresses.
    Output:  an object with `start` and `stop`.
    """

    def __init__(self, sessions: Callable[[], sessionmaker[Session]], settings: SocSettings) -> None:
        watch = HealthWatch(lambda: critical_checks(settings.consul_url))
        self._workers = [
            Worker("detection", settings.detection_interval_seconds,
                   lambda: detection_job(sessions, watch)),
        ]
        if settings.graph_feed_enabled:
            self._workers.append(
                Worker("graph-feed", settings.graph_interval_seconds, GraphJob(sessions))
            )
        if settings.event_retention_days:
            self._workers.append(
                Worker("retention", _RETENTION_INTERVAL_SECONDS,
                       lambda: retention_job(sessions, settings))
            )

    def start(self) -> None:
        """Purpose: begin every job. Inputs: none. Output: None."""
        for worker in self._workers:
            worker.start()

    def stop(self) -> None:
        """Purpose: end every job. Inputs: none. Output: None."""
        for worker in self._workers:
            worker.stop()
        close_driver()
