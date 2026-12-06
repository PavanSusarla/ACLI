from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_communications_and_convos"
down_revision: Union[str, None] = "0001_identity_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Customers are tenant-owned profiles referenced by conversations and messages.
    op.create_table(
        "customers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("company", sa.String(255), nullable=True),
        sa.Column("phone", sa.String(50), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_customers_org_id"),
    )
    op.create_index("ix_customers_organization_id", "customers", ["organization_id"])

    # --- conversations ---
    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("first_communication_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("last_communication_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("topic", sa.String(length=255), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="active"),
        sa.Column("total_communications", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "last_activity_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "tags", sa.ARRAY(sa.String()), nullable=False, server_default=sa.text("'{}'::varchar[]")
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_conversations_org_id"),
        sa.ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            ["customers.organization_id", "customers.id"],
            name="fk_conversations_customer_tenant",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conversations_organization_id", "conversations", ["organization_id"])
    op.create_index("ix_conversations_customer_id", "conversations", ["customer_id"])
    op.create_index(
        "ix_conversations_first_communication_id", "conversations", ["first_communication_id"]
    )
    op.create_index(
        "ix_conversations_last_communication_id", "conversations", ["last_communication_id"]
    )
    op.create_index("ix_conversations_last_activity_at", "conversations", ["last_activity_at"])

    # --- communications ---
    op.create_table(
        "communications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True, index=True),
        sa.Column("direction", sa.String(length=20), nullable=False, server_default="inbound"),
        sa.Column("channel", sa.String(length=50), nullable=False),
        sa.Column(
            "provider_message_id", sa.String(length=255), nullable=True, unique=True, index=True
        ),
        sa.Column("external_message_id", sa.String(length=255), nullable=True),
        sa.Column("raw_ref", sa.String(length=500), nullable=True),
        sa.Column("normalized", sa.Text(), nullable=True),
        sa.Column("schema_version", sa.String(length=32), nullable=False, server_default="1.0"),
        sa.Column(
            "processing_status", sa.String(length=50), nullable=False, server_default="pending"
        ),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=True, index=True),
        sa.Column("subject", sa.String(length=255), nullable=True),
        sa.Column("message_text", sa.Text(), nullable=False),
        sa.Column("message_html", sa.Text(), nullable=True),
        sa.Column("sender_name", sa.String(length=255), nullable=True),
        sa.Column("sender_email", sa.String(length=255), nullable=True),
        sa.Column("sender_phone", sa.String(length=50), nullable=True),
        sa.Column("company", sa.String(length=255), nullable=True),
        sa.Column("consent", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("consent_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "tags", sa.ARRAY(sa.String()), nullable=False, server_default=sa.text("'{}'::varchar[]")
        ),
        sa.Column("source", sa.String(length=50), nullable=False, server_default="web_form"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_communications_org_id"),
        sa.ForeignKeyConstraint(
            ["organization_id", "conversation_id"],
            ["conversations.organization_id", "conversations.id"],
            name="fk_communications_conversation_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            ["customers.organization_id", "customers.id"],
            name="fk_communications_customer_tenant",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_communications_organization_id", "communications", ["organization_id"])
    op.create_index("ix_communications_channel", "communications", ["channel"])
    op.create_index("ix_communications_received_at", "communications", ["received_at"])
    op.create_foreign_key(
        "fk_conversations_first_comm_tenant",
        "conversations",
        "communications",
        ["organization_id", "first_communication_id"],
        ["organization_id", "id"],
    )
    op.create_foreign_key(
        "fk_conversations_last_comm_tenant",
        "conversations",
        "communications",
        ["organization_id", "last_communication_id"],
        ["organization_id", "id"],
    )

    # --- attachments ---
    op.create_table(
        "attachments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("communication_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("s3_key", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("scan_status", sa.String(length=50), nullable=False, server_default="pending"),
        sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_attachments_org_id"),
        sa.ForeignKeyConstraint(
            ["organization_id", "communication_id"],
            ["communications.organization_id", "communications.id"],
            name="fk_attachments_communication_tenant",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_attachments_scan_status", "attachments", ["scan_status"])
    op.create_index("ix_attachments_organization_id", "attachments", ["organization_id"])

    # RLS is forced even for table owners; an empty tenant context denies access.
    for table in ("customers", "conversations", "communications", "attachments"):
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
    op.drop_table("attachments")
    op.drop_constraint("fk_conversations_first_comm_tenant", "conversations", type_="foreignkey")
    op.drop_constraint("fk_conversations_last_comm_tenant", "conversations", type_="foreignkey")
    op.drop_table("communications")
    op.drop_table("conversations")
    op.drop_table("customers")
