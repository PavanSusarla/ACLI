"""Conversation model — grouped threads of related communications.

A conversation represents a continuous thread with one customer across
channels and time. Multiple communications can be linked to one conversation.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    ARRAY,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from acli.db.base import Base, utc_now
from acli.db.models.tenant import OrgId, TenantMixin, UUIDPk

if TYPE_CHECKING:
    from acli.db.models.communications import Communication
    from acli.db.models.customers import Customer


class Conversation(Base, TenantMixin):
    """A threaded conversation with a customer, potentially spanning channels."""

    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_conversations_org_id"),
        ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            ["customers.organization_id", "customers.id"],
            name="fk_conversations_customer_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "first_communication_id"],
            ["communications.organization_id", "communications.id"],
            name="fk_conversations_first_comm_tenant",
            use_alter=True,
        ),
        ForeignKeyConstraint(
            ["organization_id", "last_communication_id"],
            ["communications.organization_id", "communications.id"],
            name="fk_conversations_last_comm_tenant",
            use_alter=True,
        ),
    )

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True, index=True)
    # The earliest communication in the thread, used for ordering
    first_communication_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True, index=True)
    # The most recent communication
    last_communication_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True, index=True)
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
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
    # Tags for categorization
    tags: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, nullable=False)

    # Relationships
    communications: Mapped[list["Communication"]] = relationship(
        "Communication", back_populates="conversation", foreign_keys="Communication.conversation_id"
    )
    customer: Mapped["Customer | None"] = relationship("Customer", back_populates="conversations")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Conversation id={self.id} customer_id={self.customer_id} status={self.status}>"
