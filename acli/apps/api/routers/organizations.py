"""Authenticated organization workspace endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from acli.core.config import get_settings
from acli.core.errors import NotFoundError
from acli.db.models.identities import OrganizationMembership
from acli.db.models.organizations import Organization
from acli.db.session import get_session
from apps.api.dependencies.auth import require_organization_membership

router = APIRouter(
    prefix=f"/api/{get_settings().api_version}/organizations",
    tags=["organizations"],
)


class CurrentWorkspaceResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    membership_status: str
    is_organization_admin: bool


@router.get("/current", response_model=CurrentWorkspaceResponse)
async def current_workspace(
    membership: OrganizationMembership = Depends(require_organization_membership),
    session: AsyncSession = Depends(get_session),
) -> CurrentWorkspaceResponse:
    """Return the selected workspace after verifying active membership."""
    organization = await session.get(Organization, membership.organization_id)
    if organization is None:
        raise NotFoundError(message="Organization not found")
    return CurrentWorkspaceResponse(
        id=organization.id,
        name=organization.name,
        slug=organization.slug,
        membership_status=membership.status,
        is_organization_admin=membership.is_organization_admin,
    )
