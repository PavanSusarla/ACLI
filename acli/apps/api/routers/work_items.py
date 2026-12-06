"""Authorized work-item browsing and lifecycle transitions."""

import hashlib
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from acli.core.config import get_settings
from acli.core.errors import ConflictError, NotFoundError, ValidationError
from acli.db.base import utc_now
from acli.db.models.communications import Communication
from acli.db.models.identities import OrganizationMembership
from acli.db.models.teams import Team
from acli.db.models.work_items import (
    Assignment,
    WorkItem,
    WorkItemCommunication,
    WorkItemNote,
    WorkItemStatusHistory,
)
from acli.db.session import get_session
from acli.outbox.service import add_outbox_event
from acli.work_management.service import transition_work_item
from apps.api.dependencies.auth import require_permission

router = APIRouter(prefix=f"/api/{get_settings().api_version}/work-items", tags=["work-items"])


class WorkItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    work_item_number: str | None
    item_type: str
    status: str
    priority: str | None
    intent_code: str
    confidence: float | None
    title: str | None
    description: str | None
    origin_communication_id: UUID
    customer_id: UUID | None
    requires_human_review: bool
    evidence: list[dict]
    row_version: int
    resolved_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class StatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    from_status: str | None
    to_status: str
    actor_membership_id: UUID | None
    reason: str | None
    changed_at: datetime


class WorkItemDetailResponse(WorkItemResponse):
    history: list[StatusHistoryResponse]
    notes: list["WorkItemNoteResponse"] = []
    assignment: "AssignmentResponse | None" = None


class WorkItemNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    author_membership_id: UUID
    body: str
    created_at: datetime


class WorkItemNoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    body: str = Field(min_length=1, max_length=10_000)


class WorkItemStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: str = Field(
        pattern=r"^(OPEN|IN_PROGRESS|WAITING_CUSTOMER|WAITING_INTERNAL|RESOLVED|CLOSED|REOPENED|CANCELLED|DUPLICATE|NEEDS_REVIEW)$"
    )
    expected_row_version: int = Field(ge=1)
    reason: str | None = Field(default=None, max_length=2_000)


class ManualWorkItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    communication_id: UUID
    item_type: str = Field(
        pattern=r"^(LEAD|SUPPORT_TICKET|COMPLAINT|UPGRADE_OPPORTUNITY|BUG_REPORT|FEATURE_REQUEST|CHANGE_REQUEST|PROJECT_ENQUIRY|BILLING_REQUEST|GENERAL_REQUEST)$"
    )
    intent_code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=20_000)


class AssignmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    team_id: UUID | None = None
    assignee_membership_id: UUID | None = None
    expected_row_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=2_000)

    @model_validator(mode="after")
    def require_assignment_target(self) -> "AssignmentUpdate":
        if self.team_id is None and self.assignee_membership_id is None:
            raise ValueError("team_id or assignee_membership_id is required")
        return self


class AssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    work_item_id: UUID
    team_id: UUID | None
    assignee_membership_id: UUID | None
    assigned_by_membership_id: UUID | None
    active: bool
    override_reason: str | None
    created_at: datetime


@router.post("", response_model=WorkItemResponse, status_code=201)
async def create_work_item(
    payload: ManualWorkItemCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    membership: OrganizationMembership = Depends(require_permission("work_items:create")),
    session: AsyncSession = Depends(get_session),
) -> WorkItemResponse:
    if (
        not idempotency_key
        or not idempotency_key.strip()
        or len(idempotency_key) > 200
        or not idempotency_key.isprintable()
    ):
        raise ValidationError(message="A valid Idempotency-Key header is required")

    communication = await session.scalar(
        select(Communication).where(
            Communication.organization_id == membership.organization_id,
            Communication.id == payload.communication_id,
        )
    )
    if communication is None:
        raise NotFoundError(message="Communication not found")

    key_material = (
        f"manual-v1|{membership.organization_id}|{payload.communication_id}|{idempotency_key}"
    ).encode("utf-8")
    server_key = hashlib.sha256(key_material).hexdigest()
    statement = (
        insert(WorkItem)
        .values(
            organization_id=membership.organization_id,
            item_type=payload.item_type,
            status="NEW",
            intent_code=payload.intent_code,
            intent_position=0,
            title=payload.title,
            description=payload.description,
            origin_communication_id=payload.communication_id,
            requires_human_review=False,
            evidence=[],
            idempotency_key=server_key,
        )
        .on_conflict_do_nothing(index_elements=[WorkItem.organization_id, WorkItem.idempotency_key])
        .returning(WorkItem.id)
    )
    created_id = await session.scalar(statement)
    if created_id is None:
        existing = await session.scalar(
            select(WorkItem).where(
                WorkItem.organization_id == membership.organization_id,
                WorkItem.idempotency_key == server_key,
            )
        )
        if existing is None:
            raise ConflictError(message="Work-item creation conflict could not be reconciled")
        if (
            existing.item_type != payload.item_type
            or existing.intent_code != payload.intent_code
            or existing.title != payload.title
            or existing.description != payload.description
        ):
            raise ConflictError(message="Idempotency-Key was used for a different work item")
        return WorkItemResponse.model_validate(existing)

    item = await session.scalar(
        select(WorkItem).where(
            WorkItem.organization_id == membership.organization_id,
            WorkItem.id == created_id,
        )
    )
    if item is None:
        raise NotFoundError(message="Created work item could not be loaded")
    session.add_all(
        [
            WorkItemCommunication(
                organization_id=membership.organization_id,
                work_item_id=item.id,
                communication_id=payload.communication_id,
                relation="origin",
            ),
            WorkItemStatusHistory(
                organization_id=membership.organization_id,
                work_item_id=item.id,
                from_status=None,
                to_status="NEW",
                actor_membership_id=membership.id,
                reason="Created manually by an authorized organization member",
            ),
        ]
    )
    add_outbox_event(
        session,
        communication_id=payload.communication_id,
        event_type="work_item.created",
        payload={
            "work_item_id": str(item.id),
            "communication_id": str(payload.communication_id),
            "status": item.status,
            "row_version": item.row_version,
        },
    )
    await session.commit()
    return WorkItemResponse.model_validate(item)


@router.get("", response_model=list[WorkItemResponse])
async def list_work_items(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10_000),
    membership: OrganizationMembership = Depends(require_permission("work_items:read")),
    session: AsyncSession = Depends(get_session),
) -> list[WorkItemResponse]:
    result = await session.scalars(
        select(WorkItem)
        .where(WorkItem.organization_id == membership.organization_id)
        .order_by(WorkItem.created_at.desc(), WorkItem.id)
        .limit(limit)
        .offset(offset)
    )
    return [WorkItemResponse.model_validate(item) for item in result]


@router.get("/{work_item_id}", response_model=WorkItemDetailResponse)
async def get_work_item(
    work_item_id: UUID,
    membership: OrganizationMembership = Depends(require_permission("work_items:read")),
    session: AsyncSession = Depends(get_session),
) -> WorkItemDetailResponse:
    item = await session.scalar(
        select(WorkItem).where(
            WorkItem.organization_id == membership.organization_id,
            WorkItem.id == work_item_id,
        )
    )
    if item is None:
        raise NotFoundError(message="Work item not found")
    history = await session.scalars(
        select(WorkItemStatusHistory)
        .where(
            WorkItemStatusHistory.organization_id == membership.organization_id,
            WorkItemStatusHistory.work_item_id == work_item_id,
        )
        .order_by(WorkItemStatusHistory.changed_at, WorkItemStatusHistory.id)
    )
    notes = await session.scalars(
        select(WorkItemNote)
        .where(
            WorkItemNote.organization_id == membership.organization_id,
            WorkItemNote.work_item_id == work_item_id,
        )
        .order_by(WorkItemNote.created_at, WorkItemNote.id)
    )
    assignment = await session.scalar(
        select(Assignment).where(
            Assignment.organization_id == membership.organization_id,
            Assignment.work_item_id == work_item_id,
            Assignment.active.is_(True),
        )
    )
    return WorkItemDetailResponse(
        **WorkItemResponse.model_validate(item).model_dump(),
        history=[StatusHistoryResponse.model_validate(change) for change in history],
        notes=[WorkItemNoteResponse.model_validate(note) for note in notes],
        assignment=AssignmentResponse.model_validate(assignment) if assignment else None,
    )


@router.post("/{work_item_id}/notes", response_model=WorkItemNoteResponse, status_code=201)
async def add_work_item_note(
    work_item_id: UUID,
    payload: WorkItemNoteCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    membership: OrganizationMembership = Depends(require_permission("work_items:update")),
    session: AsyncSession = Depends(get_session),
) -> WorkItemNoteResponse:
    """Add an immutable, retry-safe employee note to a work item."""
    if (
        not idempotency_key
        or not idempotency_key.strip()
        or len(idempotency_key) > 200
        or not idempotency_key.isprintable()
    ):
        raise ValidationError(message="A valid Idempotency-Key header is required")
    item = await session.scalar(
        select(WorkItem).where(
            WorkItem.organization_id == membership.organization_id,
            WorkItem.id == work_item_id,
        )
    )
    if item is None:
        raise NotFoundError(message="Work item not found")
    key_material = f"note-v1|{membership.organization_id}|{work_item_id}|{idempotency_key}"
    server_key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()
    statement = (
        insert(WorkItemNote)
        .values(
            organization_id=membership.organization_id,
            work_item_id=work_item_id,
            author_membership_id=membership.id,
            idempotency_key=server_key,
            body=payload.body,
        )
        .on_conflict_do_nothing(
            index_elements=[
                WorkItemNote.organization_id,
                WorkItemNote.work_item_id,
                WorkItemNote.idempotency_key,
            ]
        )
        .returning(WorkItemNote.id)
    )
    note_id = await session.scalar(statement)
    if note_id is None:
        note = await session.scalar(
            select(WorkItemNote).where(
                WorkItemNote.organization_id == membership.organization_id,
                WorkItemNote.work_item_id == work_item_id,
                WorkItemNote.idempotency_key == server_key,
            )
        )
        if note is None:
            raise ConflictError(message="Note creation conflict could not be reconciled")
        if note.body != payload.body:
            raise ConflictError(message="Idempotency-Key was used for a different note")
        return WorkItemNoteResponse.model_validate(note)
    note = await session.scalar(
        select(WorkItemNote).where(
            WorkItemNote.organization_id == membership.organization_id,
            WorkItemNote.id == note_id,
        )
    )
    if note is None:
        raise NotFoundError(message="Created note could not be loaded")
    await session.commit()
    return WorkItemNoteResponse.model_validate(note)


@router.patch("/{work_item_id}/status", response_model=WorkItemResponse)
async def update_work_item_status(
    work_item_id: UUID,
    payload: WorkItemStatusUpdate,
    membership: OrganizationMembership = Depends(require_permission("work_items:update")),
    session: AsyncSession = Depends(get_session),
) -> WorkItemResponse:
    item = await transition_work_item(
        session,
        organization_id=membership.organization_id,
        work_item_id=work_item_id,
        expected_row_version=payload.expected_row_version,
        new_status=payload.status,
        actor_membership_id=membership.id,
        reason=payload.reason,
    )
    await session.commit()
    return WorkItemResponse.model_validate(item)


@router.put("/{work_item_id}/assignment", response_model=AssignmentResponse)
async def assign_work_item(
    work_item_id: UUID,
    payload: AssignmentUpdate,
    membership: OrganizationMembership = Depends(require_permission("work_items:assign")),
    session: AsyncSession = Depends(get_session),
) -> AssignmentResponse:
    item = await session.scalar(
        select(WorkItem)
        .where(
            WorkItem.organization_id == membership.organization_id,
            WorkItem.id == work_item_id,
        )
        .with_for_update()
    )
    if item is None:
        raise NotFoundError(message="Work item not found")
    if item.row_version != payload.expected_row_version:
        raise ConflictError(message="Work item was updated by another request")
    if payload.team_id is not None:
        team = await session.scalar(
            select(Team.id).where(
                Team.organization_id == membership.organization_id,
                Team.id == payload.team_id,
            )
        )
        if team is None:
            raise NotFoundError(message="Team not found")
    if payload.assignee_membership_id is not None:
        assignee = await session.scalar(
            select(OrganizationMembership.id).where(
                OrganizationMembership.organization_id == membership.organization_id,
                OrganizationMembership.id == payload.assignee_membership_id,
                OrganizationMembership.status == "active",
            )
        )
        if assignee is None:
            raise NotFoundError(message="Active organization membership not found")

    current = await session.scalar(
        select(Assignment)
        .where(
            Assignment.organization_id == membership.organization_id,
            Assignment.work_item_id == item.id,
            Assignment.active.is_(True),
        )
        .with_for_update()
    )
    if current is not None:
        current.active = False
        current.ended_at = utc_now()
    assignment = Assignment(
        organization_id=membership.organization_id,
        work_item_id=item.id,
        team_id=payload.team_id,
        assignee_membership_id=payload.assignee_membership_id,
        assigned_by_membership_id=membership.id,
        active=True,
        override_reason=payload.reason,
    )
    item.row_version += 1
    session.add(assignment)
    await session.commit()
    return AssignmentResponse.model_validate(assignment)
