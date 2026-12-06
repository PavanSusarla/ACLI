"""Tenant-scoped operational counts for the workspace dashboard."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from acli.core.config import get_settings
from acli.db.models.approvals import Approval
from acli.db.models.communications import Communication
from acli.db.models.identities import OrganizationMembership
from acli.db.models.work_items import SLARecord, WorkItem
from acli.db.session import get_session
from apps.api.dependencies.auth import require_permission

router = APIRouter(prefix=f"/api/{get_settings().api_version}/dashboard", tags=["dashboard"])
_TERMINAL_STATUSES = ("CLOSED", "CANCELLED", "DUPLICATE")


class DashboardSummary(BaseModel):
    open_work_items: int
    critical_work_items: int
    needs_review: int
    pending_approvals: int
    overdue_slas: int
    communications_last_7_days: int


@router.get("/summary", response_model=DashboardSummary)
async def dashboard_summary(
    membership: OrganizationMembership = Depends(require_permission("dashboard:read")),
    session: AsyncSession = Depends(get_session),
) -> DashboardSummary:
    organization_id = membership.organization_id
    now = datetime.now(timezone.utc)
    open_count = await session.scalar(
        select(func.count(WorkItem.id)).where(
            WorkItem.organization_id == organization_id,
            WorkItem.status.not_in(_TERMINAL_STATUSES),
        )
    )
    critical_count = await session.scalar(
        select(func.count(WorkItem.id)).where(
            WorkItem.organization_id == organization_id,
            WorkItem.priority == "CRITICAL",
            WorkItem.status.not_in(_TERMINAL_STATUSES),
        )
    )
    review_count = await session.scalar(
        select(func.count(WorkItem.id)).where(
            WorkItem.organization_id == organization_id,
            (WorkItem.requires_human_review.is_(True)) | (WorkItem.status == "NEEDS_REVIEW"),
            WorkItem.status.not_in(_TERMINAL_STATUSES),
        )
    )
    pending_approvals = await session.scalar(
        select(func.count(Approval.id)).where(
            Approval.organization_id == organization_id,
            Approval.status == "pending",
        )
    )
    overdue_slas = await session.scalar(
        select(func.count(SLARecord.id)).where(
            SLARecord.organization_id == organization_id,
            SLARecord.due_at < now,
            SLARecord.completed_at.is_(None),
            SLARecord.paused_at.is_(None),
        )
    )
    recent_communications = await session.scalar(
        select(func.count(Communication.id)).where(
            Communication.organization_id == organization_id,
            Communication.received_at >= now - timedelta(days=7),
        )
    )
    return DashboardSummary(
        open_work_items=open_count or 0,
        critical_work_items=critical_count or 0,
        needs_review=review_count or 0,
        pending_approvals=pending_approvals or 0,
        overdue_slas=overdue_slas or 0,
        communications_last_7_days=recent_communications or 0,
    )
