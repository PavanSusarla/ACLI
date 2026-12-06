"""Conversation model — grouped threads of related communications.

A conversation represents a continuous thread with one customer across
channels and time. Multiple communications can be linked to one conversation.
"""

import uuid
from datetime import datetime, timezone
from typing import Annotated

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base, utc_now
from db.models.tenant import TenantMixin, UUIDPk, OrgId


class Conversation(Base, TenantMixin):
    """A threaded conversation with a customer, potentially spanning channels."""

    __tablename__ = "conversations"

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.organization_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # The earliest communication in the thread, used for ordering
    first_communication_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("communications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # The most recent communication
    last_communication_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("communications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Human-assigned topic/label
    topic: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Summary of the conversation (populated over time)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Status: active, archived, closed
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False)
    # Total communications in this conversation
    total_communications: Mapped[int] = mapped_column(default=1, nullable=False)
    # Last activity timestamp
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    # Tags for categorization
    tags: Mapped[list[str]] = mapped_column(
        default=list, nullable=False
    )

    # Relationships
    communications: Mapped[list["Communication"]] = relationship(
        "Communication", back_populates="conversation", cascade="all, delete-orphan"
    )
    customer: Mapped["Customer | None" ] = relationship(
        "Customer", back_populates="conversations", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Conversation id={self.id} customer_id={self.customer_id} status={self.status}>"
