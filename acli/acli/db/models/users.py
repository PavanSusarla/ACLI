"""User model — employee accounts within an organization."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, ForeignKeyConstraint, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from acli.db.base import Base, utc_now
from acli.db.models.tenant import OrgId, TenantMixin, UUIDPk

if TYPE_CHECKING:
    from acli.db.models.organizations import Organization
    from acli.db.models.roles import Role
    from acli.db.models.teams import TeamMember


class User(Base, TenantMixin):
    """Employee account scoped to an organization."""

    __tablename__ = "users"

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId]
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True, index=True)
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
        UniqueConstraint("organization_id", "id", name="uq_users_org_id"),
        Index(
            "uq_users_org_email_ci",
            "organization_id",
            text("lower(email)"),
            unique=True,
        ),
        ForeignKeyConstraint(
            ["organization_id", "role_id"],
            ["roles.organization_id", "roles.id"],
            name="fk_users_role_tenant",
        ),
    )

    role: Mapped[Optional["Role"]] = relationship(
        "Role",
        back_populates="users",
        primaryjoin="and_(User.organization_id == Role.organization_id, User.role_id == Role.id)",
        foreign_keys="User.role_id",
    )
    organization: Mapped["Organization"] = relationship(
        "Organization", back_populates="users", overlaps="role,users"
    )
    team_memberships: Mapped[list["TeamMember"]] = relationship(
        "TeamMember", back_populates="user", cascade="all, delete-orphan", overlaps="members,team"
    )

    @validates("email")
    def normalize_email(self, _key: str, value: str) -> str:
        """Store user email addresses in a consistent, case-insensitive form."""
        return value.strip().lower()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User id={self.id} email={self.email!r} org={self.organization_id}>"
