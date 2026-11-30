"""FastAPI application entry point for TikPlus AI Operations Assistant MVP.

Routers, error handlers, and lifespan hooks are wired incrementally per task backlog.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import FastAPI

from tikplus.core.config import get_settings


def create_app() -> FastAPI:
    """Construct the FastAPI Modular Monolith application."""
    settings = get_settings()
    app = FastAPI(
        title="TikPlus AI Operations Assistant (MVP v1)",
        version="0.1.0",
        debug=settings.app_env == "local",
        docs_url="/docs",
    )

    @app.get("/api/v1/health", tags=["system"])
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "service": "tikplus-ops-mvp",
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        }

    return app


app = create_app()
