"""Human decisions for versioned work-item proposals."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from acli.core.config import get_settings
from acli.core.errors import AuthorizationError, ConflictError, NotFoundError
from acli.db.base import utc_now
from acli.db.models.approvals import Approval
from acli.db.models.identities import OrganizationMembership
from acli.db.models.work_items import WorkItem
from acli.db.session import get_session
from acli.outbox.service import add_outbox_event
from apps.api.dependencies.auth import require_permission

router = APIRouter(prefix=f"/api/{get_settings().api_version}/approvals", tags=["approvals"])
ApprovalAction = Literal["proposal", "discount", "scope_change", "critical_complaint_close"]


class ApprovalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    work_item_id: UUID
    action_type: ApprovalAction
    description: str | None = Field(default=None, min_length=1, max_length=4_000)
    discount_percent: float | None = Field(default=None, ge=0, le=100)
    reason: str | None = Field(default=None, min_length=1, max_length=2_000)
    resolution_summary: str | None = Field(default=None, min_length=1, max_length=4_000)

    @model_validator(mode="after")
    def require_action_fields(self) -> "ApprovalCreate":
        if self.action_type in {"proposal", "scope_change"} and not self.description:
            raise ValueError("description is required for this action type")
        if self.action_type == "discount" and (self.discount_percent is None or not self.reason):
            raise ValueError("discount_percent and reason are required for discount approval")
        if self.action_type == "critical_complaint_close" and not self.resolution_summary:
            raise ValueError("resolution_summary is required for complaint closure approval")
        return self

    def action_payload(self) -> dict:
        return self.model_dump(exclude={"work_item_id", "action_type"}, exclude_none=True)


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["approved", "rejected"]
    expected_action_version: int = Field(ge=1)
    comment: str | None = Field(default=None, max_length=2_000)


class ApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    work_item_id: UUID
    action_version: int
    action_type: str
    action_payload: dict
    status: str
    requested_by_membership_id: UUID
    decided_by_membership_id: UUID | None
    decision_comment: str | None
    requested_at: datetime
    expires_at: datetime | None
    decided_at: datetime | None


@router.get("", response_model=list[ApprovalResponse])
async def list_approvals(
    status: Literal["pending", "approved", "rejected", "expired", "cancelled"] | None = None,
    membership: OrganizationMembership = Depends(require_permission("approvals:read")),
    session: AsyncSession = Depends(get_session),
) -> list[ApprovalResponse]:
    statement = select(Approval).where(Approval.organization_id == membership.organization_id)
    if status:
        statement = statement.where(Approval.status == status)
    result = await session.scalars(statement.order_by(Approval.requested_at.desc()).limit(100))
    return [ApprovalResponse.model_validate(approval) for approval in result]


@router.post("", response_model=ApprovalResponse, status_code=201)
async def request_approval(
    payload: ApprovalCreate,
    membership: OrganizationMembership = Depends(require_permission("approvals:request")),
    session: AsyncSession = Depends(get_session),
) -> ApprovalResponse:
    work_item = await session.scalar(
        select(WorkItem)
        .where(
            WorkItem.organization_id == membership.organization_id,
            WorkItem.id == payload.work_item_id,
        )
        .with_for_update()
    )
    if work_item is None:
        raise NotFoundError(message="Work item not found")
    pending = await session.scalar(
        select(Approval.id).where(
            Approval.organization_id == membership.organization_id,
            Approval.work_item_id == work_item.id,
            Approval.action_type == payload.action_type,
            Approval.status == "pending",
        )
    )
    if pending is not None:
        raise ConflictError(message="A pending approval already exists for this action")
    current_version = await session.scalar(
        select(func.max(Approval.action_version)).where(
            Approval.organization_id == membership.organization_id,
            Approval.work_item_id == work_item.id,
        )
    )
    approval = Approval(
        organization_id=membership.organization_id,
        work_item_id=work_item.id,
        action_version=(current_version or 0) + 1,
        action_type=payload.action_type,
        action_payload=payload.action_payload(),
        status="pending",
        requested_by_membership_id=membership.id,
    )
    session.add(approval)
    await session.flush()
    add_outbox_event(
        session,
        communication_id=work_item.origin_communication_id,
        event_type="approval.requested",
        payload={
            "approval_id": str(approval.id),
            "work_item_id": str(work_item.id),
            "communication_id": str(work_item.origin_communication_id),
            "action_version": approval.action_version,
            "status": "pending",
        },
    )
    await session.commit()
    return ApprovalResponse.model_validate(approval)


@router.post("/{approval_id}/decision", response_model=ApprovalResponse)
async def decide_approval(
    approval_id: UUID,
    payload: ApprovalDecision,
    membership: OrganizationMembership = Depends(require_permission("approvals:decide")),
    session: AsyncSession = Depends(get_session),
) -> ApprovalResponse:
    approval = await session.scalar(
        select(Approval)
        .where(
            Approval.organization_id == membership.organization_id,
            Approval.id == approval_id,
        )
        .with_for_update()
    )
    if approval is None:
        raise NotFoundError(message="Approval not found")
    if approval.action_version != payload.expected_action_version:
        raise ConflictError(message="Approval action version does not match")
    if approval.status != "pending":
        raise ConflictError(message="Approval is no longer pending")
    if approval.expires_at is not None and approval.expires_at <= utc_now():
        approval.status = "expired"
        approval.decided_at = utc_now()
        approval.decided_by_membership_id = membership.id
        origin_communication_id = await session.scalar(
            select(WorkItem.origin_communication_id).where(
                WorkItem.organization_id == membership.organization_id,
                WorkItem.id == approval.work_item_id,
            )
        )
        if origin_communication_id is None:
            raise NotFoundError(message="Work item not found")
        add_outbox_event(
            session,
            communication_id=origin_communication_id,
            event_type="approval.decided",
            payload={
                "approval_id": str(approval.id),
                "work_item_id": str(approval.work_item_id),
                "communication_id": str(origin_communication_id),
                "action_version": approval.action_version,
                "status": "expired",
            },
        )
        await session.commit()
        raise ConflictError(message="Approval has expired")
    if approval.requested_by_membership_id == membership.id:
        raise AuthorizationError(message="The requester cannot decide their own approval")
    approval.status = payload.decision
    approval.decided_by_membership_id = membership.id
    approval.decision_comment = payload.comment
    approval.decided_at = utc_now()
    origin_communication_id = await session.scalar(
        select(WorkItem.origin_communication_id).where(
            WorkItem.organization_id == membership.organization_id,
            WorkItem.id == approval.work_item_id,
        )
    )
    if origin_communication_id is None:
        raise NotFoundError(message="Work item not found")
    add_outbox_event(
        session,
        communication_id=origin_communication_id,
        event_type="approval.decided",
        payload={
            "approval_id": str(approval.id),
            "work_item_id": str(approval.work_item_id),
            "communication_id": str(origin_communication_id),
            "action_version": approval.action_version,
            "status": payload.decision,
        },
    )
    await session.commit()
    return ApprovalResponse.model_validate(approval)
