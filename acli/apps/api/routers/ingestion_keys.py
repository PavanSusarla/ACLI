"""Administration for revocable website ingestion keys."""

import hashlib
import secrets
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from acli.core.config import get_settings
from acli.core.errors import NotFoundError
from acli.core.tenancy import set_tenant
from acli.db.models.identities import OrganizationMembership
from acli.db.models.ingestion_keys import IngestionKey
from acli.db.session import get_session
from apps.api.dependencies.auth import require_permission

router = APIRouter(
    prefix=f"/api/{get_settings().api_version}/ingestion-keys", tags=["ingestion keys"]
)


class IngestionKeyCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    label: str = Field(min_length=1, max_length=100)


class IngestionKeyCreated(BaseModel):
    id: UUID
    label: str
    credential: str
    created_at: datetime


class IngestionKeyRevoked(BaseModel):
    id: UUID
    status: str
    revoked_at: datetime


@router.post("", response_model=IngestionKeyCreated, status_code=201)
async def create_ingestion_key(
    body: IngestionKeyCreate,
    membership: Annotated[
        OrganizationMembership, Depends(require_permission("integrations:manage"))
    ],
    session: AsyncSession = Depends(get_session),
) -> IngestionKeyCreated:
    """Issue a key once; only its SHA-256 digest is stored."""
    secret = secrets.token_urlsafe(32)
    key = IngestionKey(
        organization_id=membership.organization_id,
        key_hash=hashlib.sha256(secret.encode("utf-8")).hexdigest(),
        label=body.label.strip(),
    )
    session.add(key)
    await session.commit()
    return IngestionKeyCreated(
        id=key.id,
        label=key.label,
        credential=f"{membership.organization_id}.{key.id}.{secret}",
        created_at=key.created_at,
    )


@router.post("/{key_id}/revoke", response_model=IngestionKeyRevoked)
async def revoke_ingestion_key(
    key_id: Annotated[UUID, Path()],
    membership: Annotated[
        OrganizationMembership, Depends(require_permission("integrations:manage"))
    ],
    session: AsyncSession = Depends(get_session),
) -> IngestionKeyRevoked:
    """Revoke a key idempotently within the current organization."""
    key = await session.scalar(
        select(IngestionKey).where(
            IngestionKey.id == key_id,
            IngestionKey.organization_id == membership.organization_id,
        )
    )
    if key is None:
        raise NotFoundError(message="Ingestion key not found")
    if key.status != "revoked":
        key.status = "revoked"
        key.revoked_at = datetime.now(timezone.utc)
        await session.commit()
    set_tenant(str(membership.organization_id))
    assert key.revoked_at is not None
    return IngestionKeyRevoked(id=key.id, status=key.status, revoked_at=key.revoked_at)
