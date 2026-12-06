"""Add tenant-scoped website ingestion keys and transactional outbox."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_website_ingestion_storage"
down_revision: Union[str, None] = "0004_identities_and_memberships"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("communications", sa.Column("idempotency_key", sa.String(200), nullable=True))
    op.add_column("communications", sa.Column("raw_payload", sa.JSON(), nullable=True))
    op.execute("UPDATE communications SET raw_payload = '{}'::json WHERE raw_payload IS NULL")
    op.alter_column("communications", "raw_payload", nullable=False)
    op.create_unique_constraint(
        "uq_communications_org_idempotency",
        "communications",
        ["organization_id", "idempotency_key"],
    )

    op.create_table(
        "ingestion_keys",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key_hash", sa.String(64), nullable=False),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("status", sa.String(24), server_default="active", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id", name="uq_ingestion_keys_org_id"),
        sa.UniqueConstraint("key_hash", name="uq_ingestion_keys_hash"),
    )
    op.create_index("ix_ingestion_keys_organization_id", "ingestion_keys", ["organization_id"])

    op.create_table(
        "outbox_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("communication_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id", name="uq_outbox_org_id"),
        sa.ForeignKeyConstraint(
            ["organization_id", "communication_id"],
            ["communications.organization_id", "communications.id"],
            name="fk_outbox_communication_tenant",
        ),
    )
    op.create_index("ix_outbox_events_organization_id", "outbox_events", ["organization_id"])
    op.create_index("ix_outbox_events_communication_id", "outbox_events", ["communication_id"])
    op.create_index("ix_outbox_events_status", "outbox_events", ["status"])

    for table in ("ingestion_keys", "outbox_events"):
        op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
        op.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
        op.execute(
            sa.text(
                f'''CREATE POLICY tenant_isolation ON "{table}"
                USING (organization_id = NULLIF(current_setting('acli.tenant_id', true), '')::uuid)
                WITH CHECK (organization_id = NULLIF(current_setting('acli.tenant_id', true), '')::uuid)'''
            )
        )


def downgrade() -> None:
    op.drop_table("outbox_events")
    op.drop_table("ingestion_keys")
    op.drop_constraint("uq_communications_org_idempotency", "communications", type_="unique")
    op.drop_column("communications", "raw_payload")
    op.drop_column("communications", "idempotency_key")
