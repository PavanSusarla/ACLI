"""Tenant-context middleware.

Derives the tenant from the authenticated identity (placeholder in Milestone 0;
real OIDC/local auth populates it in Milestone 1) and sets it on the database
session via core.tenancy so row-level security can filter automatically.
"""

from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from core.logging import get_logger
from core.tenancy import clear_tenant, set_tenant

logger = get_logger("acli.api.tenant")


class TenantContextMiddleware(BaseHTTPMiddleware):
    """Attach tenant context to the request lifecycle."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        tenant_id = None
        # In Milestone 1 this will be extracted from the verified token claims.
        # For Milestone 0 we leave it unset so RLS blocks cross-tenant access.
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer ") and "demo" in auth_header.lower():
            tenant_id = "00000000-0000-0000-0000-000000000001"  # demo placeholder

        set_tenant(tenant_id) if tenant_id else clear_tenant()
        try:
            response = await call_next(request)
            return response
        finally:
            clear_tenant()
