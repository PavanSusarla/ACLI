"""Role model — permission definitions within an organization."""

import uuid
from datetime import datetime
from typing import Annotated

from sqlalchemy import Boolean, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base, utc_now
from db.models.tenant import TenantMixin, UUIDPk, OrgId


class Role(Base, TenantMixin):
    """Role-based permission definition scoped to an organization."""

    __tablename__ = "roles"

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId]
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    permissions: Mapped[list[str]] = mapped_column(default=list, nullable=False)
    is_system: Mapped[bool] = mapped_column(default=False, nullable=False)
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
        # Role slug unique per organization
    )

    users: Mapped[list["User"]] = relationship(
        "User", back_populates="role", cascade="all, delete-orphan"
    )
    organization: Mapped["Organization"] = relationship(
        "Organization", back_populates="roles"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Role id={self.id} slug={self.slug!r} org={self.organization_id}>"
