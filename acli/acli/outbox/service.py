"""Transactional outbox persistence helpers.

Publishing is performed by a separately configured worker. These helpers only
operate on the durable ORM model and never mutate event payloads implicitly.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from acli.core.tenancy import get_tenant
from acli.db.models.outbox import OutboxEvent


def add_outbox_event(
    session: AsyncSession,
    *,
    communication_id: UUID,
    event_type: str,
    payload: dict,
) -> OutboxEvent:
    """Add an outbox event to the caller's transaction."""
    organization_id = get_tenant()
    if organization_id is None:
        raise RuntimeError("tenant context is required to create an outbox event")
    event = OutboxEvent(
        organization_id=UUID(organization_id),
        communication_id=communication_id,
        event_type=event_type,
        payload=payload,
    )
    session.add(event)
    return event


async def get_pending_outbox_events(
    session: AsyncSession, organization_id: UUID | None = None
) -> list[OutboxEvent]:
    """Return pending events for the active tenant only."""
    tenant = get_tenant()
    if tenant is None:
        raise RuntimeError("tenant context is required to read outbox events")
    tenant_id = UUID(tenant)
    if organization_id is not None and organization_id != tenant_id:
        raise PermissionError("requested organization does not match active tenant")
    result = await session.scalars(
        select(OutboxEvent)
        .where(OutboxEvent.organization_id == tenant_id, OutboxEvent.status == "pending")
        .order_by(OutboxEvent.created_at)
    )
    return list(result.all())


async def mark_event_sent(session: AsyncSession, event_id: UUID) -> None:
    """Mark a pending event sent; caller commits after successful publish."""
    event = await session.scalar(select(OutboxEvent).where(OutboxEvent.id == event_id))
    if event is not None:
        event.status = "published"
        event.attempts += 1
