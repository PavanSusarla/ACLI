"""Tenant mixin and helpers for all tenant-owned tables.

Every tenant-owned table carries:
- id: UUID primary key
- organization_id: UUID, foreign key to organizations (tenant owner)
- created_at / updated_at: UTC timestamptz
"""

import uuid
from datetime import datetime
from typing import Annotated

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from acli.db.base import utc_now


class TenantMixin:
    """Mixin adding organization_id and timestamps to tenant-owned models."""

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=None, default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=None,
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


UUIDPk = Annotated[uuid.UUID, mapped_column(primary_key=True, default=uuid.uuid4)]
OrgId = Annotated[
    uuid.UUID,
    mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
]
