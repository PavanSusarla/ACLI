"""Error-handling middleware.

Maps ACLI structured exceptions to consistent JSON error responses with a
machine code, message, and correlation ID. Never leaks stack traces or
sensitive data to clients.
"""

import uuid
from typing import Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from acli.core.errors import ACLIError
from acli.core.logging import get_logger

logger = get_logger("acli.api.errors")


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    """Convert exceptions into structured error responses."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        request.state.correlation_id = correlation_id

        try:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            return response
        except ACLIError as exc:
            logger.warning(
                "acli_error",
                code=exc.code,
                status_code=exc.status_code,
                message=exc.message,
                detail=exc.detail,
                correlation_id=correlation_id,
            )
            return JSONResponse(
                status_code=exc.status_code,
                content={
                    "error": {
                        "code": exc.code,
                        "message": exc.message,
                        "correlation_id": correlation_id,
                        "detail": exc.detail,
                    }
                },
                headers={"X-Correlation-ID": correlation_id},
            )
        except Exception as exc:  # noqa: BLE001 - last-resort safety net
            logger.exception(
                "unhandled_error",
                correlation_id=correlation_id,
                error_type=type(exc).__name__,
            )
            return JSONResponse(
                status_code=500,
                content={
                    "error": {
                        "code": "internal_server_error",
                        "message": "An unexpected error occurred.",
                        "correlation_id": correlation_id,
                        "detail": {},
                    }
                },
                headers={"X-Correlation-ID": correlation_id},
            )
