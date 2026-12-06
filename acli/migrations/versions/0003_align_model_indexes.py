"""Align ORM index metadata with the initial schema."""

from typing import Sequence, Union

from alembic import op

revision: str = "0003_align_model_indexes"
down_revision: Union[str, None] = "0002_communications_and_convos"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The unique constraint already provides an index for organization slugs.
    # Communication foreign-key indexes were created by revision 0002.
    op.drop_index("ix_organizations_slug", table_name="organizations")


def downgrade() -> None:
    op.create_index("ix_organizations_slug", "organizations", ["slug"])
