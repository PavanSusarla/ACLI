"""Durable tenant-scoped work items and lifecycle records."""

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from acli.db.base import Base, utc_now
from acli.db.models.tenant import OrgId, UUIDPk


class WorkItem(Base):
    __tablename__ = "work_items"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_work_items_org_id"),
        UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_work_items_org_idempotency"
        ),
        ForeignKeyConstraint(
            ["organization_id", "origin_communication_id"],
            ["communications.organization_id", "communications.id"],
            name="fk_work_items_origin_communication_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            ["customers.organization_id", "customers.id"],
            name="fk_work_items_customer_tenant",
        ),
        CheckConstraint(
            "item_type IN ('LEAD','SUPPORT_TICKET','COMPLAINT','UPGRADE_OPPORTUNITY',"
            "'BUG_REPORT','FEATURE_REQUEST','CHANGE_REQUEST','PROJECT_ENQUIRY',"
            "'BILLING_REQUEST','GENERAL_REQUEST')",
            name="ck_work_items_type",
        ),
        CheckConstraint(
            "status IN ('NEW','OPEN','IN_PROGRESS','WAITING_CUSTOMER','WAITING_INTERNAL',"
            "'RESOLVED','CLOSED','REOPENED','CANCELLED','DUPLICATE','NEEDS_REVIEW')",
            name="ck_work_items_status",
        ),
        CheckConstraint(
            "priority IS NULL OR priority IN ('CRITICAL','HIGH','MEDIUM','LOW')",
            name="ck_work_items_priority",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_work_items_confidence",
        ),
        CheckConstraint("row_version >= 1", name="ck_work_items_row_version"),
        Index(
            "ix_work_items_org_status_priority_created",
            "organization_id",
            "status",
            "priority",
            "created_at",
        ),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    work_item_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    item_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="NEW", nullable=False)
    priority: Mapped[str | None] = mapped_column(String(16), nullable=True)
    intent_code: Mapped[str] = mapped_column(String(64), nullable=False)
    intent_position: Mapped[int] = mapped_column(nullable=False)
    confidence: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    origin_communication_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    evidence: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    row_version: Mapped[int] = mapped_column(default=1, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class WorkItemCommunication(Base):
    __tablename__ = "work_item_communications"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_work_item_communications_org_id"),
        UniqueConstraint(
            "organization_id",
            "work_item_id",
            "communication_id",
            name="uq_work_item_communications_link",
        ),
        ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_work_item_communications_work_item_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "communication_id"],
            ["communications.organization_id", "communications.id"],
            name="fk_work_item_communications_communication_tenant",
        ),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    work_item_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    communication_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    relation: Mapped[str] = mapped_column(String(24), default="supporting", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class WorkItemStatusHistory(Base):
    __tablename__ = "work_item_status_history"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_work_item_status_history_item_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "actor_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_work_item_status_history_actor_tenant",
        ),
        CheckConstraint(
            "to_status IN ('NEW','OPEN','IN_PROGRESS','WAITING_CUSTOMER','WAITING_INTERNAL','RESOLVED','CLOSED','REOPENED','CANCELLED','DUPLICATE','NEEDS_REVIEW')",
            name="ck_work_item_status_history_to",
        ),
        Index(
            "ix_work_item_status_history_org_item_changed",
            "organization_id",
            "work_item_id",
            "changed_at",
        ),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    work_item_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_membership_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class WorkItemNote(Base):
    """Append-only employee notes attached to a tenant work item."""

    __tablename__ = "work_item_notes"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "work_item_id", "idempotency_key", name="uq_work_item_notes_key"
        ),
        ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_work_item_notes_item_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "author_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_work_item_notes_author_tenant",
        ),
        Index(
            "ix_work_item_notes_org_item_created", "organization_id", "work_item_id", "created_at"
        ),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    work_item_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    author_membership_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_assignments_item_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "team_id"],
            ["teams.organization_id", "teams.id"],
            name="fk_assignments_team_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "assignee_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_assignments_assignee_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "assigned_by_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_assignments_actor_tenant",
        ),
        Index("ix_assignments_org_item_active", "organization_id", "work_item_id", "active"),
        Index(
            "uq_assignments_active_item",
            "organization_id",
            "work_item_id",
            unique=True,
            postgresql_where=text("active IS TRUE"),
        ),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    work_item_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    team_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    assignee_membership_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    assigned_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SLARecord(Base):
    __tablename__ = "sla_records"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "work_item_id", "kind", name="uq_sla_records_item_kind"
        ),
        ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_sla_records_item_tenant",
        ),
        CheckConstraint(
            "kind IN ('first_response','resolution','escalation')", name="ck_sla_records_kind"
        ),
        CheckConstraint("paused_seconds >= 0", name="ck_sla_records_paused_seconds"),
        Index(
            "ix_sla_records_due",
            "due_at",
            postgresql_where=text("breached_at IS NULL AND completed_at IS NULL"),
        ),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    work_item_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_seconds: Mapped[int] = mapped_column(default=0, nullable=False)
    breached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class WorkflowExecution(Base):
    __tablename__ = "workflow_executions"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_workflow_executions_org_id"),
        UniqueConstraint(
            "organization_id", "temporal_workflow_id", name="uq_workflow_executions_temporal_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_workflow_executions_item_tenant",
        ),
        CheckConstraint(
            "status IN ('pending','running','completed','failed','cancelled')",
            name="ck_workflow_executions_status",
        ),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    work_item_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    temporal_workflow_id: Mapped[str] = mapped_column(String(255), nullable=False)
    temporal_run_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    workflow_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
