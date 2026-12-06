"""Idempotent, tenant-scoped persistence and lifecycle operations."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from acli.core.errors import ConflictError, NotFoundError, TenantIsolationError, ValidationError
from acli.core.tenancy import get_tenant
from acli.db.base import utc_now
from acli.db.models.work_items import WorkItem, WorkItemCommunication, WorkItemStatusHistory
from acli.decision_engine.work_items import WorkItemProposal
from acli.outbox.service import add_outbox_event

_TRANSITIONS: dict[str, frozenset[str]] = {
    "NEW": frozenset({"OPEN", "NEEDS_REVIEW", "CANCELLED", "DUPLICATE"}),
    "NEEDS_REVIEW": frozenset({"NEW", "OPEN", "CANCELLED", "DUPLICATE"}),
    "OPEN": frozenset(
        {
            "IN_PROGRESS",
            "WAITING_CUSTOMER",
            "WAITING_INTERNAL",
            "RESOLVED",
            "CANCELLED",
            "DUPLICATE",
        }
    ),
    "IN_PROGRESS": frozenset(
        {"WAITING_CUSTOMER", "WAITING_INTERNAL", "RESOLVED", "CANCELLED", "DUPLICATE"}
    ),
    "WAITING_CUSTOMER": frozenset({"OPEN", "IN_PROGRESS", "RESOLVED", "CANCELLED"}),
    "WAITING_INTERNAL": frozenset({"OPEN", "IN_PROGRESS", "RESOLVED", "CANCELLED"}),
    "RESOLVED": frozenset({"CLOSED", "REOPENED"}),
    "CLOSED": frozenset({"REOPENED"}),
    "REOPENED": frozenset({"OPEN", "IN_PROGRESS", "CANCELLED"}),
    "CANCELLED": frozenset(),
    "DUPLICATE": frozenset(),
}


@dataclass(frozen=True)
class PersistedProposal:
    work_item_id: UUID
    created: bool


def _assert_tenant_context(organization_id: UUID) -> None:
    if get_tenant() != str(organization_id):
        raise TenantIsolationError(message="Tenant context does not match work-item organization")


async def persist_work_item_proposals(
    session: AsyncSession,
    *,
    organization_id: UUID,
    communication_id: UUID,
    proposals: list[WorkItemProposal],
) -> list[PersistedProposal]:
    """Create or reuse work items under tenant context and database RLS.

    The composite source FK and per-tenant idempotency constraint are the final
    authority. Replays of the same proposal return the existing record.
    """
    _assert_tenant_context(organization_id)
    seen_keys: set[str] = set()
    persisted: list[PersistedProposal] = []
    for proposal in proposals:
        if proposal.idempotency_key in seen_keys:
            raise ValidationError(message="Duplicate work-item proposals were supplied")
        seen_keys.add(proposal.idempotency_key)
        statement = (
            insert(WorkItem)
            .values(
                organization_id=organization_id,
                item_type=proposal.item_type,
                status="NEW",
                intent_code=proposal.intent_code,
                intent_position=proposal.intent_position,
                confidence=proposal.confidence,
                title=proposal.title,
                description=proposal.description,
                priority=proposal.priority,
                requires_human_review=proposal.requires_human_review,
                origin_communication_id=communication_id,
                evidence=proposal.evidence,
                idempotency_key=proposal.idempotency_key,
            )
            .on_conflict_do_nothing(
                index_elements=[WorkItem.organization_id, WorkItem.idempotency_key]
            )
            .returning(WorkItem.id)
        )
        created_id = await session.scalar(statement)
        if created_id is not None:
            item_id = created_id
            created = True
            session.add(
                WorkItemCommunication(
                    organization_id=organization_id,
                    work_item_id=item_id,
                    communication_id=communication_id,
                    relation="origin",
                )
            )
        else:
            existing = await session.scalar(
                select(WorkItem).where(
                    WorkItem.organization_id == organization_id,
                    WorkItem.idempotency_key == proposal.idempotency_key,
                )
            )
            if existing is None:
                raise ConflictError(
                    message="Work-item idempotency conflict could not be reconciled"
                )
            if (
                existing.origin_communication_id != communication_id
                or existing.intent_code != proposal.intent_code
                or existing.intent_position != proposal.intent_position
            ):
                raise ConflictError(
                    message="Work-item idempotency key conflicts with a different proposal"
                )
            item_id = existing.id
            created = False
        persisted.append(PersistedProposal(work_item_id=item_id, created=created))
    await session.flush()
    return persisted


def validate_status_transition(*, current_status: str, new_status: str, reason: str | None) -> None:
    allowed = _TRANSITIONS.get(current_status)
    if allowed is None or new_status not in allowed:
        raise ConflictError(message="Work-item status transition is not allowed")
    if new_status in {"CANCELLED", "DUPLICATE", "REOPENED"} and not (reason and reason.strip()):
        raise ValidationError(message="A reason is required for this status transition")


async def transition_work_item(
    session: AsyncSession,
    *,
    organization_id: UUID,
    work_item_id: UUID,
    expected_row_version: int,
    new_status: str,
    actor_membership_id: UUID,
    reason: str | None = None,
) -> WorkItem:
    """Atomically update status and append tenant-validated history."""
    _assert_tenant_context(organization_id)
    item = await session.scalar(
        select(WorkItem)
        .where(WorkItem.organization_id == organization_id, WorkItem.id == work_item_id)
        .with_for_update()
    )
    if item is None:
        raise NotFoundError(message="Work item not found")
    if item.row_version != expected_row_version:
        raise ConflictError(message="Work item was updated by another request")
    validate_status_transition(current_status=item.status, new_status=new_status, reason=reason)

    previous_status = item.status
    item.status = new_status
    item.row_version += 1
    if new_status == "RESOLVED":
        item.resolved_at = utc_now()
    elif new_status == "CLOSED":
        item.closed_at = utc_now()
    elif new_status == "REOPENED":
        item.resolved_at = None
        item.closed_at = None
    session.add(
        WorkItemStatusHistory(
            organization_id=organization_id,
            work_item_id=work_item_id,
            from_status=previous_status,
            to_status=new_status,
            actor_membership_id=actor_membership_id,
            reason=reason.strip() if reason else None,
        )
    )
    add_outbox_event(
        session,
        communication_id=item.origin_communication_id,
        event_type="work_item.status_changed",
        payload={
            "work_item_id": str(item.id),
            "communication_id": str(item.origin_communication_id),
            "status": new_status,
            "row_version": item.row_version,
        },
    )
    await session.flush()
    return item
