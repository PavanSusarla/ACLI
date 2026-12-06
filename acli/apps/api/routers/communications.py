"""Public website form ingestion."""

import hashlib
import hmac
import json
from collections.abc import AsyncIterator
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
)
from pydantic import (
    ValidationError as PydanticValidationError,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from acli.core.config import get_settings
from acli.core.errors import AuthenticationError, ConflictError, NotFoundError, ValidationError
from acli.core.tenancy import clear_tenant, set_tenant
from acli.db.models.communications import Communication
from acli.db.models.identities import OrganizationMembership
from acli.db.models.ingestion_keys import IngestionKey
from acli.db.session import get_session
from acli.outbox.service import add_outbox_event
from acli.rate_limit import check_ingestion_rate_limit
from acli.security.bot_protection import verify_website_form_bot_challenge
from apps.api.dependencies.auth import require_permission

router = APIRouter(
    prefix=f"/api/{get_settings().api_version}/communications", tags=["communications"]
)
_MAX_FORM_BODY_BYTES = 64 * 1024


class CommunicationCreate(BaseModel):
    """Validated public website enquiry payload."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    company: str | None = Field(default=None, max_length=255)
    message: str = Field(min_length=1, max_length=20_000)
    consent: bool


class IngestionAccepted(BaseModel):
    communication_id: UUID
    accepted: bool = True
    duplicate: bool = False


class CommunicationInboxItem(BaseModel):
    communication_id: UUID
    received_at: datetime
    channel: str
    subject: str | None
    sender_name: str | None
    sender_email: str | None
    company: str | None
    message_text: str
    processing_status: str


@router.get("/inbox", response_model=list[CommunicationInboxItem])
async def list_communications(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10_000),
    membership: OrganizationMembership = Depends(require_permission("communications:read")),
    session: AsyncSession = Depends(get_session),
) -> list[CommunicationInboxItem]:
    """List tenant-scoped source messages without returning raw payloads."""
    result = await session.scalars(
        select(Communication)
        .where(Communication.organization_id == membership.organization_id)
        .order_by(Communication.received_at.desc(), Communication.id)
        .limit(limit)
        .offset(offset)
    )
    return [
        CommunicationInboxItem(
            communication_id=communication.id,
            received_at=communication.received_at,
            channel=communication.channel,
            subject=communication.subject,
            sender_name=communication.sender_name,
            sender_email=communication.sender_email,
            company=communication.company,
            message_text=communication.normalized or communication.message_text,
            processing_status=communication.processing_status,
        )
        for communication in result
    ]


@router.get("/{communication_id}", response_model=CommunicationInboxItem)
async def get_communication(
    communication_id: UUID,
    membership: OrganizationMembership = Depends(require_permission("communications:read")),
    session: AsyncSession = Depends(get_session),
) -> CommunicationInboxItem:
    communication = await session.scalar(
        select(Communication).where(
            Communication.organization_id == membership.organization_id,
            Communication.id == communication_id,
        )
    )
    if communication is None:
        raise NotFoundError(message="Communication not found")
    return CommunicationInboxItem(
        communication_id=communication.id,
        received_at=communication.received_at,
        channel=communication.channel,
        subject=communication.subject,
        sender_name=communication.sender_name,
        sender_email=communication.sender_email,
        company=communication.company,
        message_text=communication.normalized or communication.message_text,
        processing_status=communication.processing_status,
    )


async def require_ingestion_key(
    credential: str | None = Header(default=None, alias="X-ACLI-Ingestion-Key"),
) -> AsyncIterator[IngestionKey]:
    """Verify an opaque tenant key; the tenant selector is never sufficient alone."""
    parts = (credential or "").split(".")
    try:
        organization_id, key_id = UUID(parts[0]), UUID(parts[1])
        secret = parts[2]
        if len(parts) != 3 or len(secret) < 32:
            raise ValueError
    except (ValueError, IndexError) as exc:
        raise AuthenticationError(message="A valid ingestion key is required") from exc

    set_tenant(str(organization_id))
    try:
        key: IngestionKey | None = None
        async for session in get_session():
            key = await session.scalar(
                select(IngestionKey).where(
                    IngestionKey.organization_id == organization_id,
                    IngestionKey.id == key_id,
                    IngestionKey.status == "active",
                    IngestionKey.revoked_at.is_(None),
                )
            )
        expected = hashlib.sha256(secret.encode("utf-8")).hexdigest()
        if key is None or not hmac.compare_digest(key.key_hash, expected):
            raise AuthenticationError(message="A valid ingestion key is required")
        # get_session clears context when its generator closes; restore it for
        # downstream rate-limit and endpoint sessions.
        set_tenant(str(organization_id))
        yield key
    finally:
        clear_tenant()


@router.post("", response_model=IngestionAccepted, status_code=202)
async def ingest_website_form(
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    turnstile_token: str | None = Header(default=None, alias="X-Turnstile-Token"),
    ingestion_key: IngestionKey = Depends(require_ingestion_key),
    session: AsyncSession = Depends(get_session),
) -> IngestionAccepted:
    """Persist a validated website form and outbox event without synchronous AI work."""
    if (
        not idempotency_key
        or not idempotency_key.strip()
        or len(idempotency_key) > 200
        or not idempotency_key.isprintable()
    ):
        raise ValidationError(message="A valid Idempotency-Key header is required")

    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError as exc:
            raise ValidationError(message="Content-Length header is invalid") from exc
        if declared_length < 0 or declared_length > _MAX_FORM_BODY_BYTES:
            raise ValidationError(message="Website form payload is too large")
    try:
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > _MAX_FORM_BODY_BYTES:
                raise ValidationError(message="Website form payload is too large")
        raw_payload = json.loads(body)
        payload = CommunicationCreate.model_validate(raw_payload)
    except ValidationError:
        raise
    except (ValueError, PydanticValidationError, UnicodeDecodeError) as exc:
        raise ValidationError(message="Website form payload is invalid") from exc
    if not isinstance(raw_payload, dict):
        raise ValidationError(message="Website form payload must be a JSON object")

    settings = get_settings()
    if settings.rate_limit_enabled:
        await check_ingestion_rate_limit(
            organization_id=ingestion_key.organization_id,
            key_id=ingestion_key.id,
            limit=settings.rate_limit_requests_per_minute,
            redis_url=settings.redis_url,
        )

    existing = await session.scalar(
        select(Communication).where(
            Communication.organization_id == ingestion_key.organization_id,
            Communication.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.raw_payload != raw_payload:
            raise ConflictError(message="Idempotency-Key was already used with a different payload")
        return IngestionAccepted(communication_id=existing.id, duplicate=True)

    await verify_website_form_bot_challenge(turnstile_token)

    communication = Communication(
        organization_id=ingestion_key.organization_id,
        idempotency_key=idempotency_key,
        raw_payload=raw_payload,
        raw_payload_bytes=bytes(body),
        direction="inbound",
        channel="web_form",
        source="web_form",
        processing_status="pending",
        sender_name=payload.name,
        sender_email=str(payload.email),
        company=payload.company,
        message_text=payload.message,
        consent=payload.consent,
    )
    session.add(communication)
    try:
        await session.flush()
        add_outbox_event(
            session,
            communication_id=communication.id,
            event_type="communication.received",
            payload={"communication_id": str(communication.id), "channel": "web_form"},
        )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        existing = await session.scalar(
            select(Communication).where(
                Communication.organization_id == ingestion_key.organization_id,
                Communication.idempotency_key == idempotency_key,
            )
        )
        if existing is None:
            raise
        if existing.raw_payload != raw_payload:
            raise ConflictError(
                message="Idempotency-Key was already used with a different payload"
            ) from exc
        return IngestionAccepted(communication_id=existing.id, duplicate=True)
    return IngestionAccepted(communication_id=communication.id)
