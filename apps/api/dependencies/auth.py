"""Authentication dependencies (Milestone 0 placeholder).

Milestone 1 implements real OAuth 2.0 / OIDC through a documented identity
adapter with a safe local dev configuration. Until then, authentication is a
thin placeholder that never bypasses authorization.
"""

from fastapi import Header, HTTPException, status

from core.errors import AuthenticationError, AuthorizationError
from core.logging import get_logger

logger = get_logger("acli.api.auth")


async def get_current_user_id(authorization: str | None = Header(default=None)) -> str | None:
    """Placeholder: extract current user id from the Authorization header.

    Returns None when no credentials are present (public endpoints such as the
    website enquiry form and health check remain reachable). Real token
    verification is implemented in Milestone 1.
    """
    if not authorization:
        return None
    if not authorization.startswith("Bearer "):
        raise AuthenticationError(message="Invalid authorization header scheme")
    token = authorization[len("Bearer "):]
    # Milestone 0: accept the token as an opaque user id placeholder.
    # Milestone 1: verify JWT/OIDC and return the subject.
    return token


async def require_tenant(tenant_id: str | None) -> str:
    """Require a tenant context; raise if absent."""
    if not tenant_id:
        raise AuthorizationError(message="Tenant context required")
    return tenant_id
