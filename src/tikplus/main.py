"""FastAPI application entry point for TikPlus AI Operations Assistant MVP.

Routers, error handlers, and lifespan hooks are wired incrementally per task backlog.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from tikplus.core.config import get_settings
from tikplus.core.errors import (
    APIError,
    api_error_handler,
    http_exception_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from tikplus.core.logging import RequestIdMiddleware, setup_logging


def create_app() -> FastAPI:
    """Construct the FastAPI Modular Monolith application."""
    settings = get_settings()
    setup_logging(log_level=settings.log_level)

    app = FastAPI(
        title="TikPlus AI Operations Assistant (MVP v1)",
        version="0.1.0",
        debug=settings.app_env == "local",
        docs_url="/docs",
    )

    app.add_middleware(RequestIdMiddleware)

    app.add_exception_handler(APIError, api_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_error_handler)

    @app.get("/api/v1/health", tags=["system"])
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "service": "tikplus-ops-mvp",
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        }

    return app


app = create_app()
