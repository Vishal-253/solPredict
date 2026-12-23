"""FastAPI application factory for the solPredict research dashboard."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from .errors import ApiError, StrictJSONResponse, api_error_handler, error_response
from .routes import (
    datasets,
    forecast,
    health,
    metrics,
    models,
    optimize,
    overview,
    power,
    simulation,
    weather,
)
from .services import AppServices
from .settings import Settings, load_settings

logger = logging.getLogger("solpredict.web")


def _ensure_src_on_path(project_root: Path) -> None:
    src_dir = (project_root / "src").resolve()
    if src_dir.is_dir() and str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or load_settings()
    _ensure_src_on_path(cfg.project_root)

    app = FastAPI(
        title="solPredict Research Dashboard API",
        version="1.0.0",
        description=(
            "Read-only local research API for AI/ML Integrated Solar Tracking and Weather "
            "Monitoring System Using IoT. Exposes verified project datasets, benchmark "
            "metrics, offline replay simulations, and cached read-only inference adapters."
        ),
        default_response_class=StrictJSONResponse,
    )
    app.state.settings = cfg
    app.state.services = AppServices.create(cfg)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    app.add_exception_handler(ApiError, api_error_handler)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Request, exc: RequestValidationError):
        details = [
            {
                "loc": [str(part) for part in err.get("loc", ())],
                "msg": err.get("msg", "Invalid value"),
                "type": err.get("type", "validation_error"),
            }
            for err in exc.errors()
        ]
        return error_response(422, "validation_error", "Request validation failed", details)

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(_request: Request, exc: StarletteHTTPException):
        code = "not_found" if exc.status_code == 404 else "http_error"
        return error_response(exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def unexpected_error_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled backend error: %s", type(exc).__name__)
        return error_response(500, "internal_error", "An unexpected server error occurred")

    app.include_router(health.router)
    app.include_router(overview.router)
    app.include_router(datasets.router)
    app.include_router(models.router)
    app.include_router(metrics.router)
    app.include_router(weather.router)
    app.include_router(forecast.router)
    app.include_router(power.router)
    app.include_router(optimize.router)
    app.include_router(simulation.router)

    return app


app = create_app()
