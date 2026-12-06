"""Team and team membership models."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKeyConstraint, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from acli.db.base import Base, utc_now
from acli.db.models.tenant import OrgId, TenantMixin, UUIDPk

if TYPE_CHECKING:
    from acli.db.models.organizations import Organization
    from acli.db.models.users import User


class Team(Base, TenantMixin):
    """Team within an organization (sales, support, engineering, etc.)."""

    __tablename__ = "teams"

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId]
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, default=None, nullable=True)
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
        UniqueConstraint("organization_id", "slug", name="uq_teams_org_slug"),
        UniqueConstraint("organization_id", "id", name="uq_teams_org_id"),
    )

    organization: Mapped["Organization"] = relationship("Organization", back_populates="teams")
    members: Mapped[list["TeamMember"]] = relationship(
        "TeamMember",
        back_populates="team",
        cascade="all, delete-orphan",
        overlaps="team_memberships,user",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Team id={self.id} name={self.name!r} org={self.organization_id}>"


class TeamMember(Base, TenantMixin):
    """Employee-team relationship."""

    __tablename__ = "team_members"

    id: Mapped[UUIDPk]
    organization_id: Mapped[OrgId]
    team_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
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
        UniqueConstraint("team_id", "user_id", name="uq_team_members_team_user"),
        ForeignKeyConstraint(
            ["organization_id", "team_id"],
            ["teams.organization_id", "teams.id"],
            name="fk_team_members_team_tenant",
        ),
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["users.organization_id", "users.id"],
            name="fk_team_members_user_tenant",
        ),
    )

    team: Mapped["Team"] = relationship(
        "Team", back_populates="members", overlaps="user,team_memberships"
    )
    user: Mapped["User"] = relationship(
        "User", back_populates="team_memberships", overlaps="members,team"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<TeamMember team={self.team_id} user={self.user_id} org={self.organization_id}>"
