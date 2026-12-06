"""Human approval records bound to a specific proposed-action version."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from acli.db.base import Base, utc_now
from acli.db.models.tenant import OrgId, UUIDPk


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "work_item_id", "action_version", name="uq_approvals_item_version"
        ),
        ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_approvals_work_item_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "requested_by_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_approvals_requester_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "decided_by_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_approvals_decider_tenant",
        ),
        CheckConstraint("action_version >= 1", name="ck_approvals_action_version"),
        CheckConstraint(
            "status IN ('pending','approved','rejected','expired','cancelled')",
            name="ck_approvals_status",
        ),
        CheckConstraint(
            "expires_at IS NULL OR expires_at > requested_at", name="ck_approvals_expiry"
        ),
        CheckConstraint(
            "(status = 'pending' AND decided_at IS NULL AND decided_by_membership_id IS NULL) OR (status <> 'pending' AND decided_at IS NOT NULL AND decided_by_membership_id IS NOT NULL)",
            name="ck_approvals_decision_state",
        ),
        Index("ix_approvals_org_status_requested", "organization_id", "status", "requested_at"),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    work_item_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    action_version: Mapped[int] = mapped_column(nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    action_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    requested_by_membership_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    decided_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    decision_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
