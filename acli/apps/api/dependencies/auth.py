"""OIDC token verification and organization-membership authorization."""

import asyncio
import time
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

import httpx
from fastapi import Depends, Header
from jose import JWTError, jwt
from sqlalchemy import select

from acli.core.config import get_settings
from acli.core.errors import AuthenticationError, AuthorizationError
from acli.core.tenancy import clear_tenant, set_tenant
from acli.db.models.identities import Identity, OrganizationMembership
from acli.db.models.roles import Role
from acli.db.session import get_session

_CACHE_TTL_SECONDS = 300
_oidc_cache: dict[str, tuple[float, dict[str, Any], dict[str, Any]]] = {}
_oidc_cache_lock = asyncio.Lock()
_ALLOWED_ALGORITHMS = {"RS256", "ES256"}
_LOCAL_ISSUER = "urn:acli:local-development"
_LOCAL_AUDIENCE = "acli-api"


def create_local_access_token(subject: str, secret: str, *, lifetime_seconds: int = 900) -> str:
    """Issue a short-lived token for the configured local-only identity."""
    now = int(time.time())
    return jwt.encode(
        {
            "iss": _LOCAL_ISSUER,
            "sub": subject,
            "aud": _LOCAL_AUDIENCE,
            "iat": now,
            "exp": now + lifetime_seconds,
        },
        secret,
        algorithm="HS256",
    )


async def verify_local_bearer(authorization: str | None) -> tuple[str, str]:
    """Validate the explicitly non-production local development token."""
    settings = get_settings()
    if settings.app_env != "local" or settings.auth_provider != "local":
        raise AuthenticationError(message="Local authentication is not enabled")
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthenticationError(message="Bearer authentication is required")
    token = authorization[7:].strip()
    try:
        claims = jwt.decode(
            token,
            settings.secret_key,
            algorithms=["HS256"],
            audience=_LOCAL_AUDIENCE,
            issuer=_LOCAL_ISSUER,
            options={"require_exp": True, "require_sub": True, "require_iat": True},
        )
    except JWTError as exc:
        raise AuthenticationError(message="Bearer token is invalid or expired") from exc
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise AuthenticationError(message="Bearer token subject is invalid")
    return _LOCAL_ISSUER, subject


async def verify_bearer(authorization: str | None) -> tuple[str, str]:
    """Dispatch to the configured identity adapter."""
    settings = get_settings()
    if settings.auth_provider == "local":
        return await verify_local_bearer(authorization)
    return await verify_oidc_bearer(authorization)


async def _load_oidc_metadata(issuer: str, discovery_url: str | None) -> tuple[dict, dict]:
    now = time.monotonic()
    async with _oidc_cache_lock:
        cached = _oidc_cache.get(issuer)
        if cached and cached[0] > now:
            return cached[1], cached[2]

        url = discovery_url or f"{issuer.rstrip('/')}/.well-known/openid-configuration"
        timeout = httpx.Timeout(5.0, connect=3.0)
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
                discovery_response = await client.get(url)
                discovery_response.raise_for_status()
                metadata = discovery_response.json()
                if not isinstance(metadata, dict) or metadata.get("issuer") != issuer:
                    raise AuthenticationError(message="OIDC issuer metadata mismatch")
                jwks_uri = metadata.get("jwks_uri")
                if not isinstance(jwks_uri, str) or not jwks_uri:
                    raise AuthenticationError(message="OIDC signing keys are unavailable")
                jwks_response = await client.get(jwks_uri)
                jwks_response.raise_for_status()
                jwks = jwks_response.json()
        except AuthenticationError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise AuthenticationError(message="Unable to validate OIDC token") from exc

        if not isinstance(jwks, dict) or not isinstance(jwks.get("keys"), list):
            raise AuthenticationError(message="OIDC signing keys are invalid")
        _oidc_cache[issuer] = (now + _CACHE_TTL_SECONDS, metadata, jwks)
        return metadata, jwks


async def verify_oidc_bearer(authorization: str | None) -> tuple[str, str]:
    """Return verified (issuer, subject); never accepts opaque or unsigned tokens."""
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthenticationError(message="Bearer authentication is required")
    token = authorization[7:].strip()
    if not token:
        raise AuthenticationError(message="Bearer token is empty")

    settings = get_settings()
    issuer = settings.oidc_issuer
    audience = settings.oidc_client_id
    if settings.auth_provider != "oidc" or not issuer or not audience:
        raise AuthenticationError(message="OIDC authentication is not configured")

    try:
        header = jwt.get_unverified_header(token)
    except JWTError as exc:
        raise AuthenticationError(message="Invalid bearer token") from exc
    algorithm = header.get("alg")
    key_id = header.get("kid")
    if algorithm not in _ALLOWED_ALGORITHMS or not isinstance(key_id, str):
        raise AuthenticationError(message="Unsupported bearer token signing key")

    metadata, jwks = await _load_oidc_metadata(issuer, settings.oidc_discovery_url)
    key = next(
        (
            candidate
            for candidate in jwks["keys"]
            if isinstance(candidate, dict)
            and candidate.get("kid") == key_id
            and candidate.get("alg", algorithm) == algorithm
            and candidate.get("use", "sig") == "sig"
        ),
        None,
    )
    if key is None:
        raise AuthenticationError(message="Bearer token signing key was not found")

    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=[algorithm],
            audience=audience,
            issuer=issuer,
            options={"require_exp": True, "require_sub": True, "require_iat": True},
        )
    except JWTError as exc:
        raise AuthenticationError(message="Bearer token is invalid or expired") from exc
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise AuthenticationError(message="Bearer token subject is invalid")
    if metadata.get("issuer") != issuer:
        raise AuthenticationError(message="OIDC issuer metadata mismatch")
    return issuer, subject


async def require_organization_membership(
    authorization: str | None = Header(default=None),
    organization_id: str | None = Header(default=None, alias="X-Organization-ID"),
) -> AsyncIterator[OrganizationMembership]:
    """Authorize verified identity membership and scope RLS for the request.

    The organization header is only a selector. Access is granted only when
    the verified issuer/subject has an active membership in that organization.
    """
    issuer, subject = await verify_bearer(authorization)
    try:
        tenant_id = UUID(organization_id or "")
    except ValueError as exc:
        raise AuthorizationError(message="A valid organization selection is required") from exc

    set_tenant(str(tenant_id))
    try:
        async for session in get_session():
            statement = (
                select(OrganizationMembership)
                .join(Identity, Identity.id == OrganizationMembership.identity_id)
                .where(
                    OrganizationMembership.organization_id == tenant_id,
                    OrganizationMembership.status == "active",
                    Identity.issuer == issuer,
                    Identity.subject == subject,
                )
            )
            membership = (await session.execute(statement)).scalar_one_or_none()
        if membership is None:
            raise AuthorizationError(message="Organization membership is required")
        # get_session clears context when its generator closes; restore it for
        # downstream route dependencies and the endpoint body.
        set_tenant(str(tenant_id))
        yield membership
    finally:
        clear_tenant()


def require_permission(permission: str):
    """Build a dependency requiring tenant-admin status or a role permission."""

    async def check_permission(
        membership: OrganizationMembership = Depends(require_organization_membership),
    ) -> OrganizationMembership:
        if membership.is_organization_admin:
            return membership
        if membership.role_id is None:
            raise AuthorizationError(message="Required permission is missing")

        allowed = False
        async for session in get_session():
            role = await session.scalar(
                select(Role).where(
                    Role.id == membership.role_id,
                    Role.organization_id == membership.organization_id,
                )
            )
            allowed = role is not None and permission in role.permissions
        if not allowed:
            raise AuthorizationError(message="Required permission is missing")
        set_tenant(str(membership.organization_id))
        return membership

    return check_permission
