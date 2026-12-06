"""Transactional outbox service.

Responsibilities:
- Write communication and outbox event in one database session
- Provide a session-scoped "outbox aware" writer
- Mark events as sent after publisher succeeds
- Per-tenant isolation via organization_id

Key concept: the outbox lives within the same SQLAlchemy session as the
communication, so either both are persisted or neither is (atomic via commit).
The publisher runs separately (or in the same process) and sends pending events
to the queue, then marks them as sent.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.tenancy import get_tenant


class OutboxRecord:
    """Represents a pending outbox event.

    Attributes:
        event_type: The type of event (e.g., "communication.received")
        payload: The JSON-serializable payload
        status: Current status ("pending", "sent", "failed")
        attempts: Number of delivery attempts
        available_at: Timestamp until which the event is not redelivered
    """

    def __init__(self, event_type: str, payload: dict, organization_id: str):
        self.event_id = None  # assigned by DB
        self.event_type = event_type
        self.payload = payload
        self.status = "pending"
        self.attempts = 0
        self.organization_id = organization_id
        self.available_at = None  # set if currently being processed
        self.created_at = None  # assigned by DB


def add_outbox_event(session: Session, event_type: str, payload: dict) -> OutboxRecord:
    """Add a pending outbox event to the current session.

    Must be called within a transaction that also persists the associated
    communication. The event will be marked as sent by the publisher.

    Args:
        session: SQLAlchemy async session
        event_type: The event type string
        payload: The event payload dict

    Returns:
        The OutboxRecord instance (ID assigned by DB on commit)
    """
    organization_id = get_tenant() or "unknown"
    payload["organization_id"] = organization_id
    payload["event_type"] = event_type

    from packages.outbox import OutboxRecord as Or

    outbox_record = Or(
        event_type=event_type,
        payload=payload,
        organization_id=organization_id,
    )
    session.add(outbox_record)
    return outbox_record


def get_pending_outbox_events(session: Session, organization_id: str | None = None):
    """Query pending outbox events, optionally filtered by organization.

    Args:
        session: SQLAlchemy async session
        organization_id: If provided, only return events for this tenant

    Returns:
        List of OutboxRecord with status="pending"
    """
    from packages.outbox import OutboxRecord as Or

    query = select(Or).where(Or.status == "pending")
    if organization_id:
        query = query.where(Or.organization_id == organization_id)
    query = query.order_by(Or.created_at)

    result = session.execute(query)
    return list(result.scalars().all())


def mark_event_sent(session: Session, event_id) -> None:
    """Mark an outbox event as sent after successful delivery.

    Args:
        session: SQLAlchemy async session
        event_id: The DB-assigned event ID
    """
    from packages.outbox import OutboxRecord as Or

    event = session.get(Or, event_id)
    if event:
        event.status = "sent"
        event.attempts = 0  # reset on success
        event.available_at = None