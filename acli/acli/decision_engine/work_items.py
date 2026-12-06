"""Deterministic work-item type selection and retry-safe identity helpers."""

import hashlib
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from acli.intelligence.schemas import DetectedIntent

WorkItemType = Literal[
    "LEAD",
    "SUPPORT_TICKET",
    "COMPLAINT",
    "UPGRADE_OPPORTUNITY",
    "BUG_REPORT",
    "FEATURE_REQUEST",
    "CHANGE_REQUEST",
    "PROJECT_ENQUIRY",
    "BILLING_REQUEST",
    "GENERAL_REQUEST",
]

DEFAULT_WORK_ITEM_TYPES: dict[str, WorkItemType | None] = {
    "NEW_SALES_LEAD": "LEAD",
    "CUSTOMER_SUPPORT": "SUPPORT_TICKET",
    "COMPLAINT": "COMPLAINT",
    "SERVICE_UPGRADE": "UPGRADE_OPPORTUNITY",
    "CROSS_SELL": "UPGRADE_OPPORTUNITY",
    "BUG_REPORT": "BUG_REPORT",
    "FEATURE_REQUEST": "FEATURE_REQUEST",
    "CHANGE_REQUEST": "CHANGE_REQUEST",
    "PROJECT_QUERY": "PROJECT_ENQUIRY",
    "BILLING_REQUEST": "BILLING_REQUEST",
    "ADMIN_REQUEST": "GENERAL_REQUEST",
    "GENERAL_ENQUIRY": "GENERAL_REQUEST",
    "SPAM": None,
}


class WorkItemProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    intent_code: str
    intent_position: int = Field(ge=0)
    item_type: WorkItemType
    confidence: float = Field(ge=0, le=1)
    evidence_reference_count: int = Field(ge=1)
    idempotency_key: str = Field(pattern=r"^[a-f0-9]{64}$")
    title: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=20_000)
    priority: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"] | None = None
    requires_human_review: bool = False
    evidence: list[dict] = Field(default_factory=list, max_length=100)


class WorkItemGenerationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    proposals: tuple[WorkItemProposal, ...]
    quarantined_intent_positions: tuple[int, ...]
    unsupported_intent_positions: tuple[int, ...]


def work_item_idempotency_key(
    organization_id: UUID,
    communication_id: UUID,
    intent_position: int,
    *,
    operation: str = "create",
) -> str:
    """Stable tenant-scoped key; the database still enforces uniqueness."""
    if intent_position < 0:
        raise ValueError("intent_position must not be negative")
    if not operation or len(operation) > 32:
        raise ValueError("operation must be 1 to 32 characters")
    material = (f"v1|{organization_id}|{communication_id}|{intent_position}|{operation}").encode(
        "utf-8"
    )
    return hashlib.sha256(material).hexdigest()


def generate_work_item_proposals(
    *,
    organization_id: UUID,
    communication_id: UUID,
    intents: list[DetectedIntent],
    tenant_type_overrides: dict[str, WorkItemType | None] | None = None,
) -> WorkItemGenerationResult:
    """Turn validated intents into typed proposals without creating records.

    SPAM is explicitly quarantined. Unknown intent types are returned for
    human review. Similarity never merges or suppresses separate proposals.
    """
    type_map = {**DEFAULT_WORK_ITEM_TYPES, **(tenant_type_overrides or {})}
    proposals: list[WorkItemProposal] = []
    quarantined: list[int] = []
    unsupported: list[int] = []
    for position, intent in enumerate(intents):
        if intent.type not in type_map:
            unsupported.append(position)
            continue
        item_type = type_map[intent.type]
        if item_type is None:
            quarantined.append(position)
            continue
        proposals.append(
            WorkItemProposal(
                intent_code=intent.type,
                intent_position=position,
                item_type=item_type,
                confidence=intent.confidence,
                evidence_reference_count=len(intent.evidence),
                idempotency_key=work_item_idempotency_key(
                    organization_id, communication_id, position
                ),
            )
        )
    return WorkItemGenerationResult(
        proposals=tuple(proposals),
        quarantined_intent_positions=tuple(quarantined),
        unsupported_intent_positions=tuple(unsupported),
    )
