"""Use organization IDs as the only tenant key and normalize user email uniqueness."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011_tenant_key_email_ci"
down_revision: Union[str, None] = "0010_fix_approval_guard_json"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # organization_id was only a duplicate of organizations.id. Refuse to drop
    # it if any stored row violates that invariant.
    op.execute(
        sa.text(
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM organizations
                    WHERE organization_id IS DISTINCT FROM id
                ) THEN
                    RAISE EXCEPTION
                        'organizations.organization_id differs from organizations.id';
                END IF;
            END
            $$
            """
        )
    )
    op.drop_index("ix_organizations_organization_id", table_name="organizations")
    op.drop_column("organizations", "organization_id")

    op.drop_constraint("uq_users_org_email", "users", type_="unique")
    op.drop_index("ix_users_email", table_name="users")
    op.create_index(
        "uq_users_org_email_ci",
        "users",
        ["organization_id", sa.text("lower(email)")],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_users_org_email_ci", table_name="users")
    op.create_unique_constraint("uq_users_org_email", "users", ["organization_id", "email"])
    op.create_index("ix_users_email", "users", ["email"], unique=False)

    op.add_column("organizations", sa.Column("organization_id", sa.Uuid(), nullable=True))
    op.execute("UPDATE organizations SET organization_id = id")
    op.alter_column("organizations", "organization_id", nullable=False)
    op.create_index(
        "ix_organizations_organization_id",
        "organizations",
        ["organization_id"],
        unique=False,
    )
