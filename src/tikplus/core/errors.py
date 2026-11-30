"""Canonical APIError exception and FastAPI error handlers.

Every expected domain error raises ``APIError`` which the registered handler
serializes into the standard envelope::

    {"error": {"code": "...", "message": "...", "requestId": "...", "details": {...}}}

Validation errors, HTTP exceptions, and unhandled exceptions are also mapped
to the canonical envelope without leaking secrets or stack traces.
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

_HTTP_STATUS_CODE_MAP: dict[int, str] = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "INVALID_STATE_TRANSITION",
    422: "VALIDATION_ERROR",
}


class APIError(Exception):
    """Domain error mapped to an HTTP status code and canonical envelope."""

    def __init__(
        self,
        *,
        code: str,
        message: str,
        status_code: int,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


def _get_request_id(request: Request) -> str:
    """Extract the request ID previously set by the logging middleware."""
    request_id: str | UUID | None = getattr(request.state, "request_id", None)
    return str(request_id) if request_id is not None else "unknown"


def _error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Build the canonical ``APIError`` JSONResponse envelope."""
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "requestId": _get_request_id(request),
                "details": details if details is not None else {},
            },
        },
    )


async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    """Serialize an ``APIError`` into the canonical error envelope."""
    return _error_response(
        request,
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        details=exc.details,
    )


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Map FastAPI/Pydantic request validation failures to ``400 VALIDATION_ERROR``."""
    return _error_response(
        request,
        status_code=400,
        code="VALIDATION_ERROR",
        message="Request validation failed.",
        details={"errors": jsonable_encoder(exc.errors())},
    )


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    """Map framework HTTP exceptions (e.g. 404/405) to the canonical envelope."""
    code = _HTTP_STATUS_CODE_MAP.get(exc.status_code, "HTTP_ERROR")
    message = exc.detail if isinstance(exc.detail, str) else "HTTP request failed."
    return _error_response(
        request,
        status_code=exc.status_code,
        code=code,
        message=message,
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all for unhandled exceptions -> ``500 INTERNAL_ERROR``.

    Never leaks secrets, stack traces, or internal state to the client.
    """
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return _error_response(
        request,
        status_code=500,
        code="INTERNAL_ERROR",
        message="An unexpected error occurred.",
    )
