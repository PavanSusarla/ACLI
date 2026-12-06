"""Add a stable key for one communication processing pipeline run."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0014_idempotent_pipeline_runs"
down_revision: Union[str, None] = "0013_raw_payload_bytes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("processing_runs", sa.Column("pipeline_version", sa.String(32), nullable=True))
    op.create_unique_constraint(
        "uq_processing_runs_org_comm_pipeline",
        "processing_runs",
        ["organization_id", "communication_id", "pipeline_version"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_processing_runs_org_comm_pipeline", "processing_runs", type_="unique")
    op.drop_column("processing_runs", "pipeline_version")
