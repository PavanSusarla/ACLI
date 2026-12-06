"""Tenant context must remain isolated between concurrent async tasks."""

import asyncio

from acli.core.tenancy import TenantContext, get_tenant


def test_tenant_context_isolated_between_async_tasks():
    async def read_in_tenant(tenant_id: str) -> str | None:
        with TenantContext(tenant_id):
            await asyncio.sleep(0)
            return get_tenant()

    async def run() -> list[str | None]:
        return await asyncio.gather(read_in_tenant("tenant-a"), read_in_tenant("tenant-b"))

    assert asyncio.run(run()) == ["tenant-a", "tenant-b"]
    assert get_tenant() is None
