"""Tenant-scoped outbox dispatch to the configured event publisher."""

from datetime import datetime, timedelta, timezone
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from acli.core.logging import get_logger
from acli.core.tenancy import get_tenant
from acli.db.models.outbox import OutboxEvent

logger = get_logger("acli.outbox")


class EventPublisher(Protocol):
    async def publish(self, event: OutboxEvent) -> str: ...


async def dispatch_pending_events(
    session: AsyncSession,
    publisher: EventPublisher,
    *,
    batch_size: int = 100,
) -> tuple[int, int]:
    """Publish one tenant's due events and commit retry state atomically.

    The caller must create the session after setting trusted tenant context.
    Database row locks prevent two dispatchers for the same tenant from
    publishing the same row concurrently. Delivery is at least once: a crash
    after publish but before commit may redeliver, so consumers deduplicate by
    the stable ``event_id`` included in every message.
    """
    tenant = get_tenant()
    if tenant is None:
        raise RuntimeError("tenant context is required to dispatch outbox events")
    if batch_size < 1 or batch_size > 1000:
        raise ValueError("batch_size must be between 1 and 1000")

    result = await session.scalars(
        select(OutboxEvent)
        .where(
            OutboxEvent.status == "pending",
            OutboxEvent.available_at <= datetime.now(timezone.utc),
        )
        .order_by(OutboxEvent.created_at, OutboxEvent.id)
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )
    events = list(result.all())
    published = 0
    retried = 0
    for event in events:
        if str(event.organization_id) != tenant:
            raise RuntimeError("outbox query returned an event outside the active tenant")
        try:
            await publisher.publish(event)
        except Exception as exc:  # delivery errors are persisted without leaking provider details
            event.attempts += 1
            event.available_at = datetime.now(timezone.utc) + timedelta(
                seconds=min(5 * (2 ** min(event.attempts - 1, 10)), 3600)
            )
            retried += 1
            logger.warning(
                "outbox_publish_failed",
                event_id=str(event.id),
                organization_id=tenant,
                attempt=event.attempts,
                error_type=type(exc).__name__,
            )
        else:
            event.status = "published"
            event.attempts += 1
            published += 1

    if events:
        await session.commit()
    return published, retried
