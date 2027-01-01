"""
background.py - the two jobs soc-service runs by itself.

They are separate threads so that a slow or missing graph never delays
detection.

Author: Colile
"""

from __future__ import annotations

import logging
from collections.abc import Callable

import httpx
from sqlalchemy.orm import Session, sessionmaker

from kg.loader.connection import close_driver, database_name, get_driver
from soc.collector.health import critical_checks

from app.repositories.event_repository import EventRepository
from app.services.detection_service import detect
from app.services.graph_service import GraphFeed, prepare_graph
from app.services.health_watch import HealthWatch
from app.services.worker import Worker
from app.settings import SocSettings

_logger = logging.getLogger(__name__)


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

    def start(self) -> None:
        """Purpose: begin both jobs. Inputs: none. Output: None."""
        for worker in self._workers:
            worker.start()

    def stop(self) -> None:
        """Purpose: end both jobs. Inputs: none. Output: None."""
        for worker in self._workers:
            worker.stop()
        close_driver()
