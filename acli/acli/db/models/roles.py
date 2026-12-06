"""Role model — permission definitions within an organization."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from acli.db.base import Base, utc_now
from acli.db.models.tenant import OrgId, TenantMixin, UUIDPk

if TYPE_CHECKING:
    from acli.db.models.organizations import Organization
    from acli.db.models.users import User


class Role(Base, TenantMixin):
    """Role-based permission definition scoped to an organization."""

    __tablename__ = "roles"

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId]
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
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
        UniqueConstraint("organization_id", "id", name="uq_roles_org_id"),
        UniqueConstraint("organization_id", "slug", name="uq_roles_org_slug"),
    )

    users: Mapped[list["User"]] = relationship(
        "User",
        back_populates="role",
        primaryjoin="and_(Role.organization_id == User.organization_id, Role.id == User.role_id)",
        foreign_keys="User.role_id",
    )
    organization: Mapped["Organization"] = relationship("Organization", back_populates="roles")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Role id={self.id} slug={self.slug!r} org={self.organization_id}>"
