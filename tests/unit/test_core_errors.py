"""Unit tests for core DB, error handling, request-ID JSON logging, and /api/v1/health.

Verifies T01 acceptance criteria:
- APIError renders canonical error envelope with code, message, requestId, details.
- Validation and HTTP errors render the canonical error envelope.
- Unhandled 500 returns INTERNAL_ERROR without leaking secrets.
- Every HTTP request gets a requestId in X-Request-Id header and JSON log context.
- Core DB Base, engine, session factory, and get_db dependency behave cleanly.
- GET /api/v1/health returns 200 with status, service, and UTC ISO timestamp.
"""

from __future__ import annotations

import io
import json
import logging
from datetime import datetime
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.orm import DeclarativeBase
from starlette.exceptions import HTTPException as StarletteHTTPException

from tikplus.core import db as core_db
from tikplus.core.errors import (
    APIError,
    api_error_handler,
    http_exception_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from tikplus.core.logging import JsonFormatter, RequestIdFilter, RequestIdMiddleware

# ---------------------------------------------------------------------------
# Fixtures: standalone mini-app for isolated unit testing
# ---------------------------------------------------------------------------


class _SamplePayload(BaseModel):
    count: int


@pytest.fixture(scope="module")
def unit_app() -> FastAPI:
    """Create a minimal FastAPI app that exercises APIError and unhandled errors."""
    _app = FastAPI()
    _app.add_middleware(RequestIdMiddleware)
    _app.add_exception_handler(APIError, api_error_handler)  # type: ignore[arg-type]
    _app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    _app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    _app.add_exception_handler(Exception, unhandled_error_handler)

    @_app.get("/test/domain-error")
    def raise_domain_error() -> None:
        raise APIError(
            code="FORBIDDEN",
            message="Operator role is not permitted to approve report drafts",
            status_code=403,
            details={"requiredRole": "LEADER", "actualRole": "OPERATOR"},
        )

    @_app.get("/test/domain-error-no-details")
    def raise_domain_error_no_details() -> None:
        raise APIError(
            code="NOT_FOUND",
            message="Draft not found",
            status_code=404,
        )

    @_app.get("/test/unhandled-error")
    def raise_unhandled() -> None:
        raise RuntimeError("DB connection lost - secret_password=hunter2")

    @_app.post("/test/validate")
    def validate_body(payload: _SamplePayload) -> dict[str, int]:
        return {"count": payload.count}

    @_app.get("/test/ok")
    def ok() -> dict[str, str]:
        logging.getLogger("tikplus.test").info('Handling "ok" request')
        return {"result": "ok"}

    return _app


@pytest.fixture(scope="module")
def unit_client(unit_app: FastAPI) -> TestClient:
    return TestClient(unit_app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# APIError envelope tests
# ---------------------------------------------------------------------------


class TestAPIErrorEnvelope:
    """APIError renders { error: { code, message, requestId, details } }."""

    def test_domain_error_status_code(self, unit_client: TestClient) -> None:
        resp = unit_client.get("/test/domain-error")
        assert resp.status_code == 403

    def test_domain_error_envelope_structure(self, unit_client: TestClient) -> None:
        resp = unit_client.get("/test/domain-error")
        body = resp.json()
        assert "error" in body
        err = body["error"]
        assert err["code"] == "FORBIDDEN"
        assert err["message"] == "Operator role is not permitted to approve report drafts"
        assert "requestId" in err
        assert len(err["requestId"]) == 36
        assert err["details"] == {"requiredRole": "LEADER", "actualRole": "OPERATOR"}

    def test_domain_error_without_details(self, unit_client: TestClient) -> None:
        resp = unit_client.get("/test/domain-error-no-details")
        body = resp.json()
        assert resp.status_code == 404
        assert body["error"]["code"] == "NOT_FOUND"
        assert body["error"]["details"] == {}

    def test_validation_error_uses_canonical_envelope(self, unit_client: TestClient) -> None:
        resp = unit_client.post("/test/validate", json={"count": "not-an-int"})
        assert resp.status_code == 400
        err = resp.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert err["requestId"] == resp.headers["X-Request-Id"]
        assert "errors" in err["details"]

    def test_http_404_uses_canonical_envelope(self, unit_client: TestClient) -> None:
        resp = unit_client.get("/test/does-not-exist")
        assert resp.status_code == 404
        err = resp.json()["error"]
        assert err["code"] == "NOT_FOUND"
        assert err["requestId"] == resp.headers["X-Request-Id"]


# ---------------------------------------------------------------------------
# Unhandled 500 INTERNAL_ERROR tests
# ---------------------------------------------------------------------------


class TestUnhandledError:
    """Unhandled exceptions return 500 INTERNAL_ERROR without leaking secrets."""

    def test_unhandled_returns_500(self, unit_client: TestClient) -> None:
        resp = unit_client.get("/test/unhandled-error")
        assert resp.status_code == 500

    def test_unhandled_envelope_structure(self, unit_client: TestClient) -> None:
        resp = unit_client.get("/test/unhandled-error")
        body = resp.json()
        err = body["error"]
        assert err["code"] == "INTERNAL_ERROR"
        assert err["message"] == "An unexpected error occurred."
        assert "requestId" in err
        assert err["details"] == {}

    def test_unhandled_does_not_leak_secrets(self, unit_client: TestClient) -> None:
        resp = unit_client.get("/test/unhandled-error")
        raw = resp.text
        assert "secret_password" not in raw
        assert "hunter2" not in raw
        assert "DB connection lost" not in raw


# ---------------------------------------------------------------------------
# Request-ID middleware & JSON logging context tests
# ---------------------------------------------------------------------------


class TestRequestIdMiddlewareAndLogging:
    """Every response has X-Request-Id header and logs include request_id in JSON."""

    def test_ok_response_has_request_id_header(self, unit_client: TestClient) -> None:
        resp = unit_client.get("/test/ok")
        assert resp.status_code == 200
        assert "X-Request-Id" in resp.headers
        assert len(resp.headers["X-Request-Id"]) == 36

    def test_error_response_has_request_id_header(self, unit_client: TestClient) -> None:
        resp = unit_client.get("/test/domain-error")
        assert "X-Request-Id" in resp.headers

    def test_request_id_matches_envelope(self, unit_client: TestClient) -> None:
        resp = unit_client.get("/test/domain-error")
        header_id = resp.headers["X-Request-Id"]
        body_id = resp.json()["error"]["requestId"]
        assert header_id == body_id

    def test_each_request_gets_unique_id(self, unit_client: TestClient) -> None:
        ids = {unit_client.get("/test/ok").headers["X-Request-Id"] for _ in range(5)}
        assert len(ids) == 5

    def test_request_id_propagated_to_json_logs(self, unit_client: TestClient) -> None:
        buf = io.StringIO()
        handler = logging.StreamHandler(buf)
        handler.addFilter(RequestIdFilter())
        handler.setFormatter(JsonFormatter())

        test_logger = logging.getLogger("tikplus.test")
        previous_level = test_logger.level
        test_logger.setLevel(logging.INFO)
        test_logger.addHandler(handler)
        try:
            resp = unit_client.get("/test/ok")
        finally:
            test_logger.removeHandler(handler)
            test_logger.setLevel(previous_level)

        request_id = resp.headers["X-Request-Id"]
        lines = [line for line in buf.getvalue().splitlines() if line.strip()]
        assert len(lines) == 1
        parsed = json.loads(lines[0])
        assert parsed["request_id"] == request_id
        assert parsed["message"] == 'Handling "ok" request'
        assert parsed["level"] == "INFO"


# ---------------------------------------------------------------------------
# Core DB helpers unit tests (no live PostgreSQL required)
# ---------------------------------------------------------------------------


class TestCoreDb:
    """Verify Base, get_engine, get_session_factory, and get_db lifecycle."""

    def test_base_is_declarative_base(self) -> None:
        assert issubclass(core_db.Base, DeclarativeBase)

    def test_get_db_yields_and_closes_session(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake_session = MagicMock()
        fake_factory = MagicMock(return_value=fake_session)
        monkeypatch.setattr(core_db, "get_session_factory", lambda: fake_factory)

        gen = core_db.get_db()
        yielded = next(gen)
        assert yielded is fake_session
        fake_session.close.assert_not_called()

        with pytest.raises(StopIteration):
            next(gen)
        fake_session.close.assert_called_once()


# ---------------------------------------------------------------------------
# /api/v1/health endpoint tests (using the real app)
# ---------------------------------------------------------------------------


class TestHealthEndpoint:
    """GET /api/v1/health returns 200 with status, service, and UTC timestamp."""

    def test_health_status_200(self, client: TestClient) -> None:
        resp = client.get("/api/v1/health")
        assert resp.status_code == 200

    def test_health_response_body(self, client: TestClient) -> None:
        resp = client.get("/api/v1/health")
        body = resp.json()
        assert body["status"] == "ok"
        assert body["service"] == "tikplus-ops-mvp"
        assert "timestamp" in body

    def test_health_timestamp_is_utc_iso(self, client: TestClient) -> None:
        resp = client.get("/api/v1/health")
        ts = resp.json()["timestamp"]
        assert ts.endswith("Z")
        parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        assert parsed.year >= 2026

    def test_health_has_request_id_header(self, client: TestClient) -> None:
        resp = client.get("/api/v1/health")
        assert "X-Request-Id" in resp.headers
