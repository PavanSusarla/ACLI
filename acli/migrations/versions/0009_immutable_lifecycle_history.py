"""Protect lifecycle history and approval action versions from mutation."""

from typing import Sequence, Union

from alembic import op

revision: str = "0009_immutable_lifecycle_history"
down_revision: Union[str, None] = "0008_versioned_approvals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION reject_work_item_history_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' AND pg_trigger_depth() > 1 THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'work item status history is append-only'
                USING ERRCODE = '55000';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER work_item_status_history_append_only
        BEFORE UPDATE OR DELETE ON work_item_status_history
        FOR EACH ROW EXECUTE FUNCTION reject_work_item_history_mutation()
    """)
    op.execute("""
        CREATE FUNCTION reject_approval_action_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
               OR NEW.work_item_id IS DISTINCT FROM OLD.work_item_id
               OR NEW.action_version IS DISTINCT FROM OLD.action_version
               OR NEW.action_type IS DISTINCT FROM OLD.action_type
               OR NEW.action_payload IS DISTINCT FROM OLD.action_payload
               OR NEW.requested_by_membership_id IS DISTINCT FROM OLD.requested_by_membership_id
               OR NEW.requested_at IS DISTINCT FROM OLD.requested_at
               OR NEW.expires_at IS DISTINCT FROM OLD.expires_at THEN
                RAISE EXCEPTION 'approval action version is immutable'
                    USING ERRCODE = '55000';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER approval_action_version_immutable
        BEFORE UPDATE ON approvals
        FOR EACH ROW EXECUTE FUNCTION reject_approval_action_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS approval_action_version_immutable ON approvals")
    op.execute("DROP FUNCTION IF EXISTS reject_approval_action_mutation()")
    op.execute(
        "DROP TRIGGER IF EXISTS work_item_status_history_append_only ON work_item_status_history"
    )
    op.execute("DROP FUNCTION IF EXISTS reject_work_item_history_mutation()")
