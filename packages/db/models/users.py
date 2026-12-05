"""User model — employee accounts within an organization."""

import uuid
from datetime import datetime
from typing import Annotated, Optional

from sqlalchemy import Boolean, DateTime, String, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base, utc_now
from db.models.tenant import TenantMixin, UUIDPk, OrgId


class User(Base, TenantMixin):
    """Employee account scoped to an organization."""

    __tablename__ = "users"

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId]
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("roles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False)
    is_tenant_admin: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    __table_args__ = (
        # Unique email per organization
    )

    role: Mapped[Optional["Role"]] = relationship("Role", back_populates="users")
    organization: Mapped["Organization"] = relationship(
        "Organization", back_populates="users"
    )
    team_memberships: Mapped[list["TeamMember"]] = relationship(
        "TeamMember", back_populates="user", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User id={self.id} email={self.email!r} org={self.organization_id}>"
