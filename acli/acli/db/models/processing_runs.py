"""Tenant-scoped records for versioned intelligence processing attempts."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from acli.db.base import Base, utc_now
from acli.db.models.tenant import OrgId, UUIDPk


class ProcessingRun(Base):
    """One processing attempt, including validated output and usage metadata.

    Provider and cost fields remain nullable so local schema/validation stages
    do not invent or imply a real inference provider.
    """

    __tablename__ = "processing_runs"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_processing_runs_org_id"),
        UniqueConstraint(
            "organization_id",
            "communication_id",
            "pipeline_version",
            name="uq_processing_runs_org_comm_pipeline",
        ),
        ForeignKeyConstraint(
            ["organization_id", "communication_id"],
            ["communications.organization_id", "communications.id"],
            name="fk_processing_runs_communication_tenant",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed', 'review_required')",
            name="ck_processing_runs_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_processing_runs_attempt_count"),
        CheckConstraint(
            "input_tokens IS NULL OR input_tokens >= 0", name="ck_processing_runs_input_tokens"
        ),
        CheckConstraint(
            "output_tokens IS NULL OR output_tokens >= 0", name="ck_processing_runs_output_tokens"
        ),
        CheckConstraint("cost_usd IS NULL OR cost_usd >= 0", name="ck_processing_runs_cost"),
        CheckConstraint("latency_ms IS NULL OR latency_ms >= 0", name="ck_processing_runs_latency"),
        Index(
            "ix_processing_runs_org_communication_created",
            "organization_id",
            "communication_id",
            "created_at",
        ),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    communication_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    pipeline_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    schema_version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    review_reasons: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(nullable=True)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 8), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(nullable=True)
    attempt_count: Mapped[int] = mapped_column(default=0, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
