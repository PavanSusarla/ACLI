"""SQLAlchemy declarative base with ACLI conventions.

All tenant-owned tables carry:
- id: UUID primary key
- organization_id: UUID, foreign key to organizations (tenant owner)
- created_at / updated_at: UTC timestamptz
"""

import uuid
from datetime import datetime, timezone
from typing import Annotated

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Common annotated types for reuse across models.
UUIDPk = Annotated[uuid.UUID, mapped_column(primary_key=True, default=uuid.uuid4)]
CreatedAt = Annotated[
    datetime,
    mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False),
]
UpdatedAt = Annotated[
    datetime,
    mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    ),
]


class Base(DeclarativeBase):
    """Declarative base for all ACLI ORM models."""

    pass


def utc_now() -> datetime:
    """Return current UTC time."""
    return datetime.now(timezone.utc)
