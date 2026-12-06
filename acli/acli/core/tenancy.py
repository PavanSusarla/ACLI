"""Tenancy helpers.

Tenant context is set per database transaction so that PostgreSQL row-level
security can filter queries automatically. The context never comes from a
request field; it is derived from the authenticated token by the API layer.
"""

from contextvars import ContextVar, Token

_tenant_context: ContextVar[str | None] = ContextVar("acli_tenant_id", default=None)


def set_tenant(tenant_id: str) -> None:
    """Set the current tenant context (database session scope)."""
    _tenant_context.set(tenant_id)


def get_tenant() -> str | None:
    """Get the current tenant context."""
    return _tenant_context.get()


def clear_tenant() -> None:
    """Clear the current tenant context."""
    _tenant_context.set(None)


class TenantContext:
    """Context manager for setting tenant context within a block."""

    def __init__(self, tenant_id: str) -> None:
        self.tenant_id = tenant_id
        self._token: Token[str | None] | None = None

    def __enter__(self) -> "TenantContext":
        self._token = _tenant_context.set(self.tenant_id)
        return self

    def __exit__(self, *args) -> None:
        if self._token is not None:
            _tenant_context.reset(self._token)
