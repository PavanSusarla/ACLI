"""Organization model — the top-level tenant."""

import uuid
from datetime import datetime
from typing import Annotated

from sqlalchemy import Boolean, DateTime, String, Text, event
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base, utc_now
from db.models.tenant import UUIDPk


class Organization(Base):
    """A registered business using the platform. All data is scoped to one org."""

    __tablename__ = "organizations"

    id: Mapped[UUIDPk]
    # For RLS purposes the organization's own id acts as its organization_id.
    organization_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False, default=lambda: uuid.uuid4(), index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    settings: Mapped[dict] = mapped_column(default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    users = relationship(
        "User", back_populates="organization", cascade="all, delete-orphan"
    )
    teams = relationship(
        "Team", back_populates="organization", cascade="all, delete-orphan"
    )
    roles = relationship(
        "Role", back_populates="organization", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Organization id={self.id} slug={self.slug!r}>"


@event.listens_for(Organization, "before_insert")
def _set_org_organization_id(mapper, connection, target):
    """For the root tenant table, organization_id equals the organization's own id."""
    if target.organization_id is None or target.organization_id != target.id:
        target.organization_id = target.id


