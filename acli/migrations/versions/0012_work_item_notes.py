"""Add retry-safe, append-only work item notes."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012_work_item_notes"
down_revision: Union[str, None] = "0011_tenant_key_email_ci"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "work_item_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("work_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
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
            name="fk_work_item_notes_item_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "author_membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            name="fk_work_item_notes_author_tenant",
        ),
        sa.UniqueConstraint(
            "organization_id", "work_item_id", "idempotency_key", name="uq_work_item_notes_key"
        ),
    )
    op.create_index(
        "ix_work_item_notes_org_item_created",
        "work_item_notes",
        ["organization_id", "work_item_id", "created_at"],
    )
    op.create_index("ix_work_item_notes_organization_id", "work_item_notes", ["organization_id"])
    op.execute("ALTER TABLE work_item_notes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE work_item_notes FORCE ROW LEVEL SECURITY")
    op.execute(
        """CREATE POLICY tenant_isolation ON work_item_notes
        USING (organization_id = NULLIF(current_setting('acli.tenant_id', true), '')::uuid)
        WITH CHECK (organization_id = NULLIF(current_setting('acli.tenant_id', true), '')::uuid)"""
    )
    op.execute("""
        CREATE FUNCTION reject_work_item_note_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' AND pg_trigger_depth() > 1 THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'work item notes are append-only' USING ERRCODE = '55000';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER work_item_notes_append_only
        BEFORE UPDATE OR DELETE ON work_item_notes
        FOR EACH ROW EXECUTE FUNCTION reject_work_item_note_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS work_item_notes_append_only ON work_item_notes")
    op.execute("DROP FUNCTION IF EXISTS reject_work_item_note_mutation()")
    op.drop_table("work_item_notes")
