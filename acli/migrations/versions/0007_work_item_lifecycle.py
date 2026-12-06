"""Add tenant-scoped work-item and lifecycle persistence."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_work_item_lifecycle"
down_revision: Union[str, None] = "0006_processing_runs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TENANT_TABLES = (
    "work_items",
    "work_item_communications",
    "work_item_status_history",
    "assignments",
    "sla_records",
    "workflow_executions",
)


def _enable_tenant_rls(table_name: str) -> None:
    op.execute(f'ALTER TABLE "{table_name}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{table_name}" FORCE ROW LEVEL SECURITY')
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON "{table_name}"
        USING (organization_id = NULLIF(current_setting('acli.tenant_id', true), '')::uuid)
        WITH CHECK (organization_id = NULLIF(current_setting('acli.tenant_id', true), '')::uuid)
        """
    )


def upgrade() -> None:
    op.create_table(
        "work_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("work_item_number", sa.String(32)),
        sa.Column("item_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), server_default="NEW", nullable=False),
        sa.Column("priority", sa.String(16)),
        sa.Column("intent_code", sa.String(64), nullable=False),
        sa.Column("intent_position", sa.Integer(), nullable=False),
        sa.Column("confidence", sa.Numeric(4, 3)),
        sa.Column("title", sa.String(255)),
        sa.Column("description", sa.Text()),
        sa.Column("origin_communication_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True)),
        sa.Column("requires_human_review", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("evidence", sa.JSON(), server_default=sa.text("'[]'::json"), nullable=False),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("row_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["organization_id", "origin_communication_id"],
            ["communications.organization_id", "communications.id"],
            name="fk_work_items_origin_communication_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            ["customers.organization_id", "customers.id"],
            name="fk_work_items_customer_tenant",
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_work_items_org_id"),
        sa.UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_work_items_org_idempotency"
        ),
        sa.CheckConstraint(
            "item_type IN ('LEAD','SUPPORT_TICKET','COMPLAINT','UPGRADE_OPPORTUNITY','BUG_REPORT','FEATURE_REQUEST','CHANGE_REQUEST','PROJECT_ENQUIRY','BILLING_REQUEST','GENERAL_REQUEST')",
            name="ck_work_items_type",
        ),
        sa.CheckConstraint(
            "status IN ('NEW','OPEN','IN_PROGRESS','WAITING_CUSTOMER','WAITING_INTERNAL','RESOLVED','CLOSED','REOPENED','CANCELLED','DUPLICATE','NEEDS_REVIEW')",
            name="ck_work_items_status",
        ),
        sa.CheckConstraint(
            "priority IS NULL OR priority IN ('CRITICAL','HIGH','MEDIUM','LOW')",
            name="ck_work_items_priority",
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_work_items_confidence",
        ),
        sa.CheckConstraint("intent_position >= 0", name="ck_work_items_intent_position"),
        sa.CheckConstraint("row_version >= 1", name="ck_work_items_row_version"),
    )
    op.create_index("ix_work_items_organization_id", "work_items", ["organization_id"])
    op.create_index(
        "ix_work_items_org_status_priority_created",
        "work_items",
        ["organization_id", "status", "priority", "created_at"],
    )

    op.create_table(
        "work_item_communications",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("work_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("communication_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("relation", sa.String(24), server_default="supporting", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_work_item_communications_work_item_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "communication_id"],
            ["communications.organization_id", "communications.id"],
            name="fk_work_item_communications_communication_tenant",
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_work_item_communications_org_id"),
        sa.UniqueConstraint(
            "organization_id",
            "work_item_id",
            "communication_id",
            name="uq_work_item_communications_link",
        ),
    )
    op.create_index(
        "ix_work_item_communications_organization_id",
        "work_item_communications",
        ["organization_id"],
    )

    op.create_table(
        "work_item_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("work_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", sa.String(32)),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("actor_membership_id", postgresql.UUID(as_uuid=True)),
        sa.Column("reason", sa.Text()),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_work_item_status_history_item_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "actor_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_work_item_status_history_actor_tenant",
        ),
        sa.CheckConstraint(
            "to_status IN ('NEW','OPEN','IN_PROGRESS','WAITING_CUSTOMER','WAITING_INTERNAL','RESOLVED','CLOSED','REOPENED','CANCELLED','DUPLICATE','NEEDS_REVIEW')",
            name="ck_work_item_status_history_to",
        ),
    )
    op.create_index(
        "ix_work_item_status_history_org_item_changed",
        "work_item_status_history",
        ["organization_id", "work_item_id", "changed_at"],
    )
    op.create_index(
        "ix_work_item_status_history_organization_id",
        "work_item_status_history",
        ["organization_id"],
    )

    op.create_table(
        "assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("work_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("team_id", postgresql.UUID(as_uuid=True)),
        sa.Column("assignee_membership_id", postgresql.UUID(as_uuid=True)),
        sa.Column("assigned_by_membership_id", postgresql.UUID(as_uuid=True)),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("override_reason", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_assignments_item_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "team_id"],
            ["teams.organization_id", "teams.id"],
            name="fk_assignments_team_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "assignee_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_assignments_assignee_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "assigned_by_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_assignments_actor_tenant",
        ),
    )
    op.create_index("ix_assignments_organization_id", "assignments", ["organization_id"])
    op.create_index(
        "ix_assignments_org_item_active",
        "assignments",
        ["organization_id", "work_item_id", "active"],
    )
    op.create_index(
        "uq_assignments_active_item",
        "assignments",
        ["organization_id", "work_item_id"],
        unique=True,
        postgresql_where=sa.text("active IS TRUE"),
    )

    op.create_table(
        "sla_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("work_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paused_at", sa.DateTime(timezone=True)),
        sa.Column("paused_seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("breached_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_sla_records_item_tenant",
        ),
        sa.UniqueConstraint(
            "organization_id", "work_item_id", "kind", name="uq_sla_records_item_kind"
        ),
        sa.CheckConstraint(
            "kind IN ('first_response','resolution','escalation')", name="ck_sla_records_kind"
        ),
        sa.CheckConstraint("paused_seconds >= 0", name="ck_sla_records_paused_seconds"),
    )
    op.create_index("ix_sla_records_organization_id", "sla_records", ["organization_id"])
    op.create_index(
        "ix_sla_records_due",
        "sla_records",
        ["due_at"],
        postgresql_where=sa.text("breached_at IS NULL AND completed_at IS NULL"),
    )

    op.create_table(
        "workflow_executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("work_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("temporal_workflow_id", sa.String(255), nullable=False),
        sa.Column("temporal_run_id", sa.String(255)),
        sa.Column("workflow_type", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("last_error_code", sa.String(64)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_workflow_executions_item_tenant",
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_workflow_executions_org_id"),
        sa.UniqueConstraint(
            "organization_id", "temporal_workflow_id", name="uq_workflow_executions_temporal_id"
        ),
        sa.CheckConstraint(
            "status IN ('pending','running','completed','failed','cancelled')",
            name="ck_workflow_executions_status",
        ),
    )
    op.create_index(
        "ix_workflow_executions_organization_id", "workflow_executions", ["organization_id"]
    )

    for table_name in _TENANT_TABLES:
        _enable_tenant_rls(table_name)


def downgrade() -> None:
    for table_name in reversed(_TENANT_TABLES):
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{table_name}"')
        op.drop_table(table_name)
