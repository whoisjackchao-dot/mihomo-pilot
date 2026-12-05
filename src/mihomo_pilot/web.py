"""HTTP surface: dashboard, read-only JSON API, Prometheus metrics, health.

No write endpoints exist on purpose (``R07``); switching is decided by the
engine, never by an HTTP client.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from . import metrics
from .engine import Engine
from .panel import PANEL_HTML


def create_app(engine: Engine) -> FastAPI:
    app = FastAPI(
        title="mihomo-pilot",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.get("/healthz")
    def healthz() -> JSONResponse:
        snapshot = engine.snapshot()
        return JSONResponse({"status": "ok", "state": snapshot["status"], "dry_run": snapshot["dry_run"]})

    @app.get("/api/status")
    def api_status() -> JSONResponse:
        return JSONResponse(engine.snapshot())

    @app.get("/metrics", response_class=PlainTextResponse)
    def prometheus() -> PlainTextResponse:
        return PlainTextResponse(metrics.render(engine.snapshot()), media_type="text/plain; version=0.0.4")

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(PANEL_HTML)

    return app
