"""Structured application exceptions.

ACLI uses a small hierarchy of typed exceptions so API handlers can map them
to consistent HTTP error responses (machine code, message, correlation ID).
"""

from typing import Optional


class ACLIError(Exception):
    """Base exception for all ACLI application errors."""

    code: str = "acli_error"
    status_code: int = 500

    def __init__(
        self,
        message: str,
        code: Optional[str] = None,
        status_code: Optional[int] = None,
        detail: Optional[dict] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.detail = detail or {}


class ValidationError(ACLIError):
    """Request or payload validation failure."""

    code = "validation_error"
    status_code = 400


class AuthenticationError(ACLIError):
    """Authentication failure."""

    code = "authentication_error"
    status_code = 401


class AuthorizationError(ACLIError):
    """Authorization failure (RBAC / resource-level)."""

    code = "authorization_error"
    status_code = 403


class NotFoundError(ACLIError):
    """Requested resource not found."""

    code = "not_found"
    status_code = 404


class ConflictError(ACLIError):
    """Resource conflict (e.g. idempotency key already used)."""

    code = "conflict"
    status_code = 409


class RateLimitError(ACLIError):
    """A public client exceeded its configured request rate."""

    code = "rate_limited"
    status_code = 429


class TenantIsolationError(ACLIError):
    """Cross-tenant access attempt detected."""

    code = "tenant_isolation_error"
    status_code = 403


class ExternalServiceError(ACLIError):
    """External provider or infrastructure failure."""

    code = "external_service_error"
    status_code = 502


class AIError(ACLIError):
    """AI intelligence pipeline failure."""

    code = "ai_error"
    status_code = 502


class WorkflowError(ACLIError):
    """Temporal workflow or activity failure."""

    code = "workflow_error"
    status_code = 502
