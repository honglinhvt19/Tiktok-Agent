"""Shared test fixtures for TikPlus MVP test suite.

Provides a FastAPI ``TestClient`` and helpers for unit and integration tests.
No database connection is required for unit tests in ``tests/unit/``.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tikplus.main import create_app


@pytest.fixture(scope="session")
def app() -> FastAPI:
    """Create a fresh FastAPI app instance for the test session."""
    return create_app()


@pytest.fixture(scope="session")
def client(app: FastAPI) -> TestClient:
    """Return a synchronous ``TestClient`` bound to the test app."""
    return TestClient(app, raise_server_exceptions=False)
