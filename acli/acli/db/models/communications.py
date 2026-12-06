"""Communication model — original and normalized messages.

Every communication is tenant-scoped and preserves the original payload
unchanged. Normalized content is stored separately so AI processing never
overwrites the source.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    ARRAY,
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from acli.db.base import Base, utc_now
from acli.db.models.tenant import OrgId, TenantMixin, UUIDPk

if TYPE_CHECKING:
    from acli.db.models.attachments import Attachment
    from acli.db.models.conversations import Conversation
    from acli.db.models.customers import Customer


class Communication(Base, TenantMixin):
    """An incoming/communicated message preserved in original form.

    One communication belongs to one conversation and one customer.
    A communication can produce many work items (one per business intent).
    """

    __tablename__ = "communications"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_communications_org_id"),
        UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_communications_org_idempotency"
        ),
        ForeignKeyConstraint(
            ["organization_id", "conversation_id"],
            ["conversations.organization_id", "conversations.id"],
            name="fk_communications_conversation_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            ["customers.organization_id", "customers.id"],
            name="fk_communications_customer_tenant",
        ),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # For RLS consistency on non-root tables, organization_id = id for root,
    # but for child tables it comes from the auth context.
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True, index=True)
    direction: Mapped[str] = mapped_column(String(20), default="inbound", nullable=False)
    channel: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # web_form, email, etc.
    provider_message_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, unique=True, index=True
    )  # idempotency key from provider
    idempotency_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    raw_payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    raw_payload_bytes: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    external_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_ref: Mapped[str | None] = mapped_column(
        String(500), nullable=True
    )  # S3 reference to original attachment
    normalized: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )  # AI-ready normalized content (never overwrites original)
    schema_version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    processing_status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True, index=True)
    subject: Mapped[str | None] = mapped_column(String(255), nullable=True)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)  # Always stored as plain text
    message_html: Mapped[str | None] = mapped_column(Text, nullable=True)  # Optional HTML version
    sender_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sender_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sender_phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    company: Mapped[str | None] = mapped_column(String(255), nullable=True)
    consent: Mapped[bool] = mapped_column(default=False, nullable=False)  # GDPR / marketing consent
    consent_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String), default=list, nullable=False
    )  # Free-form tags for categorization
    source: Mapped[str] = mapped_column(
        String(50), default="web_form", nullable=False
    )  # web_form, email, gmail, whatsapp, etc.

    # Relationships
    conversation: Mapped["Conversation | None"] = relationship(
        "Conversation", back_populates="communications", foreign_keys=[conversation_id]
    )
    customer: Mapped["Customer | None"] = relationship("Customer", back_populates="communications")
    attachments: Mapped[list["Attachment"]] = relationship(
        "Attachment", back_populates="communication", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<Communication id={self.id} channel={self.channel} status={self.processing_status}>"
        )
