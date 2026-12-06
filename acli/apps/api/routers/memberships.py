"""Organization membership administration endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from acli.core.config import get_settings
from acli.db.models.identities import Identity, OrganizationMembership
from acli.db.models.roles import Role
from acli.db.session import get_session
from apps.api.dependencies.auth import require_permission

router = APIRouter(
    prefix=f"/api/{get_settings().api_version}/memberships",
    tags=["memberships"],
)


class MembershipSummary(BaseModel):
    membership_id: UUID
    identity_id: UUID
    email: str | None
    subject: str
    status: str
    role_id: UUID | None
    role_name: str | None
    is_organization_admin: bool


@router.get("", response_model=list[MembershipSummary])
async def list_memberships(
    _: OrganizationMembership = Depends(require_permission("memberships:read")),
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    session: AsyncSession = Depends(get_session),
) -> list[MembershipSummary]:
    """List memberships visible to the selected organization."""
    statement = (
        select(OrganizationMembership, Identity, Role)
        .join(Identity, Identity.id == OrganizationMembership.identity_id)
        .outerjoin(
            Role,
            and_(
                Role.id == OrganizationMembership.role_id,
                Role.organization_id == OrganizationMembership.organization_id,
            ),
        )
        .order_by(OrganizationMembership.created_at, OrganizationMembership.id)
        .limit(limit)
        .offset(offset)
    )
    rows = (await session.execute(statement)).all()
    return [
        MembershipSummary(
            membership_id=membership.id,
            identity_id=identity.id,
            email=identity.email,
            subject=identity.subject,
            status=membership.status,
            role_id=membership.role_id,
            role_name=role.name if role else None,
            is_organization_admin=membership.is_organization_admin,
        )
        for membership, identity, role in rows
    ]
