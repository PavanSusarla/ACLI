"""Preserve exact inbound request bytes alongside the parsed JSON payload."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013_raw_payload_bytes"
down_revision: Union[str, None] = "0012_work_item_notes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("communications", sa.Column("raw_payload_bytes", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_column("communications", "raw_payload_bytes")
