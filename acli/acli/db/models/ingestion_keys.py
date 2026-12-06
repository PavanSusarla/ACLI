"""Revocable tenant-scoped website ingestion credentials."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from acli.db.base import Base, utc_now
from acli.db.models.tenant import UUIDPk


class IngestionKey(Base):
    __tablename__ = "ingestion_keys"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_ingestion_keys_org_id"),
        UniqueConstraint("key_hash", name="uq_ingestion_keys_hash"),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
