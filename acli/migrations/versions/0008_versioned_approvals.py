"""Add tenant-scoped version-bound human approvals."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_versioned_approvals"
down_revision: Union[str, None] = "0007_work_item_lifecycle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("work_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action_version", sa.Integer(), nullable=False),
        sa.Column("action_type", sa.String(64), nullable=False),
        sa.Column("action_payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), server_default="pending", nullable=False),
        sa.Column("requested_by_membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("decided_by_membership_id", postgresql.UUID(as_uuid=True)),
        sa.Column("decision_comment", sa.Text()),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["organization_id", "work_item_id"],
            ["work_items.organization_id", "work_items.id"],
            name="fk_approvals_work_item_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "requested_by_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_approvals_requester_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "decided_by_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_approvals_decider_tenant",
        ),
        sa.UniqueConstraint(
            "organization_id", "work_item_id", "action_version", name="uq_approvals_item_version"
        ),
        sa.CheckConstraint("action_version >= 1", name="ck_approvals_action_version"),
        sa.CheckConstraint(
            "status IN ('pending','approved','rejected','expired','cancelled')",
            name="ck_approvals_status",
        ),
        sa.CheckConstraint(
            "expires_at IS NULL OR expires_at > requested_at", name="ck_approvals_expiry"
        ),
        sa.CheckConstraint(
            "(status = 'pending' AND decided_at IS NULL AND decided_by_membership_id IS NULL) OR (status <> 'pending' AND decided_at IS NOT NULL AND decided_by_membership_id IS NOT NULL)",
            name="ck_approvals_decision_state",
        ),
    )
    op.create_index("ix_approvals_organization_id", "approvals", ["organization_id"])
    op.create_index(
        "ix_approvals_org_status_requested",
        "approvals",
        ["organization_id", "status", "requested_at"],
    )
    op.execute('ALTER TABLE "approvals" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "approvals" FORCE ROW LEVEL SECURITY')
    op.execute("""
        CREATE POLICY tenant_isolation ON approvals
        USING (organization_id = NULLIF(current_setting('acli.tenant_id', true), '')::uuid)
        WITH CHECK (organization_id = NULLIF(current_setting('acli.tenant_id', true), '')::uuid)
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON approvals")
    op.drop_table("approvals")
