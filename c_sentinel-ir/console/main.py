"""
main.py - the console's entry point: one page, served in one of two modes.

Local mode is the operator's tool. It can run the project's scripts, stop
containers and call the gateway, so it only ever listens on this machine.
Public mode is the demo on the internet. It registers a short list of routes
that read committed data and the graph, and the rest are not hidden but absent:
`console/tests/test_public_mode.py` fails if any other route appears.

Both mount the alert service's own router, so the console and `/api/v1/alerts`
serve the same alerts. No business logic lives here.

    python -m console.main                 # http://127.0.0.1:8010
    PUBLIC_MODE=true CONSOLE_HOST=0.0.0.0 PORT=8010 python -m console.main

Author: Colile
"""

from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from common.error_handlers import install_error_handlers
from common.errors import ConfigurationError
from common.health import build_health_router
from common.logging import configure_logging

from soc.alert_service.dependencies import get_alert_store
from soc.alert_service.router import router as alert_router

from console import graph_api, public_api, settings, soc_api
from console.ai_budget import AiBudget
from console.http_guard import HttpGuardMiddleware
from console.public_settings import check_startup
from console.workspace import WorkspaceRegistry, visitor_store

_SERVICE_NAME = "console"
_STATIC_DIR = Path(__file__).resolve().parent / "static"


def _add_local_routes(app: FastAPI) -> None:
    """
    Purpose: add everything only the operator of this machine may use. Imported
             here so the public process never loads the code that runs scripts.
    Inputs:  app - the application to extend.
    Output:  None.
    """
    from console import actions, gateway_proxy, graph_load_api, platform_api, stack_status

    for module in (stack_status, gateway_proxy, platform_api, graph_load_api, actions):
        app.include_router(module.router)
    app.dependency_overrides[get_alert_store] = soc_api.local_alert_store


def _add_public_routes(app: FastAPI) -> None:
    """
    Purpose: give each visitor their own alerts and limit the AI answers.
    Inputs:  app - the application to extend.
    Output:  None.
    """
    app.include_router(public_api.router)
    app.dependency_overrides[get_alert_store] = visitor_store(WorkspaceRegistry())
    app.state.ai_budget = AiBudget(
        per_visitor=settings.AI_ANSWERS_PER_VISITOR, per_day=settings.AI_ANSWERS_PER_DAY
    )


def create_app(public_mode: bool) -> FastAPI:
    """
    Purpose: build the console in one of its two modes.
    Inputs:  public_mode - True for the internet-facing demo.
    Output:  the FastAPI application.
    """
    documentation = {"docs_url": None, "redoc_url": None, "openapi_url": None}
    app = FastAPI(
        title="Sentinel-IR console", version="0.1.0", **(documentation if public_mode else {})
    )
    app.state.public_mode = public_mode
    app.add_middleware(HttpGuardMiddleware)
    install_error_handlers(app)
    app.include_router(build_health_router(_SERVICE_NAME))
    app.include_router(alert_router)
    app.include_router(soc_api.router)
    app.include_router(graph_api.router)
    (_add_public_routes if public_mode else _add_local_routes)(app)
    # Last, so every API route above wins over a same-named static file.
    app.mount("/", StaticFiles(directory=_STATIC_DIR, html=True), name="ui")
    return app


def main() -> int:
    """Purpose: check the configuration, then serve. Inputs: none.
    Output: 0 after a normal stop, 1 when the configuration is refused."""
    try:
        check_startup(os.environ, public_mode=settings.PUBLIC_MODE, host=settings.HOST)
    except ConfigurationError as exc:
        print(f"Error: {exc.message}")
        return 1
    configure_logging(_SERVICE_NAME)
    print(f"Sentinel-IR console: http://{settings.HOST}:{settings.PORT}")
    uvicorn.run(
        create_app(settings.PUBLIC_MODE),
        host=settings.HOST, port=settings.PORT, log_level="warning", server_header=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
