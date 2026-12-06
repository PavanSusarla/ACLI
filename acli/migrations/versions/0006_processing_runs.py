"""Add tenant-scoped, versioned intelligence processing runs."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_processing_runs"
down_revision: Union[str, None] = "0005_website_ingestion_storage"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "processing_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("communication_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("provider", sa.String(64)),
        sa.Column("model", sa.String(128)),
        sa.Column("prompt_version", sa.String(64)),
        sa.Column("schema_version", sa.String(32), server_default="1.0", nullable=False),
        sa.Column("result", sa.JSON()),
        sa.Column(
            "review_reasons", sa.JSON(), server_default=sa.text("'[]'::json"), nullable=False
        ),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
        sa.Column("cost_usd", sa.Numeric(14, 8)),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_code", sa.String(64)),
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
            ["organization_id", "communication_id"],
            ["communications.organization_id", "communications.id"],
            name="fk_processing_runs_communication_tenant",
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_processing_runs_org_id"),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed', 'review_required')",
            name="ck_processing_runs_status",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_processing_runs_attempt_count"),
        sa.CheckConstraint(
            "input_tokens IS NULL OR input_tokens >= 0", name="ck_processing_runs_input_tokens"
        ),
        sa.CheckConstraint(
            "output_tokens IS NULL OR output_tokens >= 0", name="ck_processing_runs_output_tokens"
        ),
        sa.CheckConstraint("cost_usd IS NULL OR cost_usd >= 0", name="ck_processing_runs_cost"),
        sa.CheckConstraint(
            "latency_ms IS NULL OR latency_ms >= 0", name="ck_processing_runs_latency"
        ),
    )
    op.create_index("ix_processing_runs_organization_id", "processing_runs", ["organization_id"])
    op.create_index(
        "ix_processing_runs_org_communication_created",
        "processing_runs",
        ["organization_id", "communication_id", "created_at"],
    )
    op.execute('ALTER TABLE "processing_runs" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "processing_runs" FORCE ROW LEVEL SECURITY')
    op.execute("""
        CREATE POLICY tenant_isolation ON processing_runs
        USING (organization_id = NULLIF(current_setting('acli.tenant_id', true), '')::uuid)
        WITH CHECK (organization_id = NULLIF(current_setting('acli.tenant_id', true), '')::uuid)
    """)


def downgrade() -> None:
    op.drop_table("processing_runs")
