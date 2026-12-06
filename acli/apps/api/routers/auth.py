"""Local-only development session endpoint and identity adapters."""

from fastapi import APIRouter
from pydantic import BaseModel

from acli.core.config import get_settings
from acli.core.errors import AuthenticationError
from apps.api.dependencies.auth import create_local_access_token

router = APIRouter(prefix=f"/api/{get_settings().api_version}/auth", tags=["authentication"])


class LocalSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 900
    environment: str = "local-development-only"


@router.post("/local/session", response_model=LocalSessionResponse)
async def create_local_session() -> LocalSessionResponse:
    """Issue a dev token only for the one configured local identity."""
    settings = get_settings()
    if settings.app_env != "local" or settings.auth_provider != "local":
        raise AuthenticationError(message="Local authentication is not enabled")
    return LocalSessionResponse(
        access_token=create_local_access_token(
            settings.local_auth_subject,
            settings.secret_key,
        )
    )
