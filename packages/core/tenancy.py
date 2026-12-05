"""Tenancy helpers.

Tenant context is set per database transaction so that PostgreSQL row-level
security can filter queries automatically. The context never comes from a
request field; it is derived from the authenticated token by the API layer.
"""

from typing import Optional

_TenantContext: Optional[str] = None


def set_tenant(tenant_id: str) -> None:
    """Set the current tenant context (database session scope)."""
    global _TenantContext
    _TenantContext = tenant_id


def get_tenant() -> Optional[str]:
    """Get the current tenant context."""
    return _TenantContext


def clear_tenant() -> None:
    """Clear the current tenant context."""
    global _TenantContext
    _TenantContext = None


class TenantContext:
    """Context manager for setting tenant context within a block."""

    def __init__(self, tenant_id: str) -> None:
        self.tenant_id = tenant_id
        self._previous: Optional[str] = None

    def __enter__(self) -> "TenantContext":
        self._previous = get_tenant()
        set_tenant(self.tenant_id)
        return self

    def __exit__(self, *args) -> None:
        if self._previous is not None:
            set_tenant(self._previous)
        else:
            clear_tenant()
