"""Tenant-context middleware.

Derives the tenant from the authenticated identity (placeholder in Milestone 0;
real OIDC/local auth populates it in Milestone 1) and sets it on the database
session via core.tenancy so row-level security can filter automatically.
"""

from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from acli.core.logging import get_logger
from acli.core.tenancy import clear_tenant

logger = get_logger("acli.api.tenant")


class TenantContextMiddleware(BaseHTTPMiddleware):
    """Attach tenant context to the request lifecycle."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Authentication is not implemented yet. Never derive tenant context
        # from an unverified header; empty context makes PostgreSQL RLS fail closed.
        clear_tenant()
        try:
            response = await call_next(request)
            return response
        finally:
            clear_tenant()
