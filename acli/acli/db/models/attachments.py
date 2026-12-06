"""Attachment model — metadata for message attachments.

Attachments are stored in S3 (or local filesystem in dev). This table
stores metadata only; the actual file lives in object storage.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from acli.db.base import Base
from acli.db.models.tenant import OrgId, TenantMixin, UUIDPk

if TYPE_CHECKING:
    from acli.db.models.communications import Communication


class Attachment(Base, TenantMixin):
    """Metadata for an attachment linked to a communication."""

    __tablename__ = "attachments"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_attachments_org_id"),
        ForeignKeyConstraint(
            ["organization_id", "communication_id"],
            ["communications.organization_id", "communications.id"],
            name="fk_attachments_communication_tenant",
        ),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    communication_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    # S3 key or local filesystem path
    s3_key: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(default=0, nullable=False)
    scan_status: Mapped[str] = mapped_column(
        String(50), default="pending", nullable=False, index=True
    )  # pending, scanning, clean, quarantined
    scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Original filename as provided by the user
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Description extracted from the attachment
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Relationship
    communication: Mapped["Communication"] = relationship(
        "Communication", back_populates="attachments"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Attachment id={self.id} comm_id={self.communication_id} mime={self.mime_type}>"
