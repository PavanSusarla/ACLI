"""Provider-neutral structured outputs for ACLI intelligence stages.

These models define and validate contracts only. Model calls, prompts, and
tenant configuration are supplied by later pipeline components.
"""

from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    model_validator,
)
from typing_extensions import Annotated

IntentCode = Annotated[
    str,
    StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{0,63}$", strip_whitespace=True, strict=True),
]
_INTENT_CODE_ADAPTER = TypeAdapter(IntentCode)
Confidence = Annotated[float, Field(ge=0.0, le=1.0)]
T = TypeVar("T")

DEFAULT_INTENT_TYPES = frozenset(
    {
        "NEW_SALES_LEAD",
        "CUSTOMER_SUPPORT",
        "COMPLAINT",
        "SERVICE_UPGRADE",
        "CROSS_SELL",
        "BUG_REPORT",
        "FEATURE_REQUEST",
        "CHANGE_REQUEST",
        "PROJECT_QUERY",
        "BILLING_REQUEST",
        "ADMIN_REQUEST",
        "GENERAL_ENQUIRY",
        "SPAM",
    }
)


class EvidenceReference(BaseModel):
    """A source-bound quote emitted by a structured model response."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_type: Literal["communication", "retrieved_record"]
    source_id: UUID
    quote: str = Field(min_length=1, max_length=2_000)


class EvidenceBackedValue(BaseModel, Generic[T]):
    """A typed extracted value with its confidence and supporting evidence."""

    model_config = ConfigDict(extra="forbid")

    value: T
    confidence: Confidence
    evidence: list[EvidenceReference] = Field(min_length=1, max_length=50)


class MessageUnderstanding(BaseModel):
    """Structured language-level observations, separate from business priority."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    language: str = Field(min_length=1, max_length=35)
    customer_type: str | None = Field(default=None, min_length=1, max_length=64)
    is_follow_up: bool
    sentiment: str = Field(min_length=1, max_length=64)
    urgency_signals: list[EvidenceReference] = Field(default_factory=list, max_length=50)
    contains_sensitive_data: bool


class DetectedIntent(BaseModel):
    """One business intent; tenant rules later decide what work it creates."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    type: IntentCode
    confidence: Confidence
    evidence: list[EvidenceReference] = Field(min_length=1, max_length=50)


class IntentClassificationOutput(BaseModel):
    """All detected intents; non-v1 intents remain explicit for triage."""

    model_config = ConfigDict(extra="forbid")

    intents: list[DetectedIntent] = Field(min_length=1, max_length=100)
    missing_fields: list[str] = Field(default_factory=list, max_length=100)


class LeadBudgetExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["UNKNOWN", "STATED", "RANGE_STATED"]
    minimum: float | None = Field(default=None, ge=0)
    maximum: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    evidence: list[EvidenceReference] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_budget_state(self) -> "LeadBudgetExtraction":
        if self.status == "UNKNOWN":
            if any(value is not None for value in (self.minimum, self.maximum, self.currency)):
                raise ValueError("unknown budget cannot contain a guessed amount or currency")
            if self.evidence:
                raise ValueError("unknown budget cannot claim supporting evidence")
        elif self.minimum is None or self.currency is None or not self.evidence:
            raise ValueError("stated budget requires an amount, currency and evidence")
        if self.status == "STATED" and self.maximum not in (None, self.minimum):
            raise ValueError("single stated budget cannot contain a range")
        if self.maximum is not None and self.minimum is not None and self.maximum < self.minimum:
            raise ValueError("budget maximum cannot be less than minimum")
        return self


class LeadTimelineExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["UNKNOWN", "STATED"]
    target_description: EvidenceBackedValue[str] | None = None

    @model_validator(mode="after")
    def validate_timeline_state(self) -> "LeadTimelineExtraction":
        if self.status == "UNKNOWN" and self.target_description is not None:
            raise ValueError("unknown timeline cannot contain a guessed target")
        if self.status == "STATED" and self.target_description is None:
            raise ValueError("stated timeline requires a source-backed description")
        return self


class LeadSpecialistOutput(BaseModel):
    """Typed lead facts; no score, priority, assignment or qualification is accepted."""

    model_config = ConfigDict(extra="forbid")

    intent: Literal["NEW_SALES_LEAD"]
    company_name: EvidenceBackedValue[str] | None = None
    requirements: list[EvidenceBackedValue[str]] = Field(default_factory=list, max_length=50)
    budget: LeadBudgetExtraction
    timeline: LeadTimelineExtraction
    buying_intent: EvidenceBackedValue[Literal["LOW", "MEDIUM", "HIGH"]] | None = None
    missing_fields: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def include_required_missing_fields(self) -> "LeadSpecialistOutput":
        missing = set(self.missing_fields)
        if self.budget.status == "UNKNOWN":
            missing.add("budget")
        if self.timeline.status == "UNKNOWN":
            missing.add("timeline")
        self.missing_fields = sorted(missing)
        return self


class GeneralSpecialistOutput(BaseModel):
    """Evidence-backed summary for an intent without a dedicated detail schema."""

    model_config = ConfigDict(extra="forbid")

    intent: IntentCode
    summary: EvidenceBackedValue[str]
    key_facts: list[EvidenceBackedValue[str]] = Field(default_factory=list, max_length=50)
    missing_fields: list[str] = Field(default_factory=list, max_length=100)


class CommunicationIntelligenceOutput(BaseModel):
    """Versioned, schema-validated output envelope for one communication."""

    model_config = ConfigDict(extra="forbid")

    communication_id: UUID
    schema_version: Literal["1.0"]
    understanding: MessageUnderstanding
    intents: list[DetectedIntent] = Field(min_length=1, max_length=100)
    missing_fields: list[str] = Field(default_factory=list, max_length=100)
    recommended_priority: str | None = Field(default=None, min_length=1, max_length=32)
    priority_reason: str | None = Field(default=None, min_length=1, max_length=1_000)
    requires_human_review: bool
    human_review_reasons: list[str] = Field(default_factory=list, max_length=50)
    guardrail_flags: list[str] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def require_explanations_for_recommendations(self) -> "CommunicationIntelligenceOutput":
        if self.requires_human_review and not self.human_review_reasons:
            raise ValueError("human-review recommendation requires at least one reason")
        if self.recommended_priority and not self.priority_reason:
            raise ValueError("priority recommendation requires a reason")
        return self


class GroundingSource(BaseModel):
    """Trusted source material prepared by tenant-scoped application code."""

    model_config = ConfigDict(extra="forbid")

    source_type: Literal["communication", "retrieved_record"]
    source_id: UUID
    organization_id: UUID
    text: str


class EvidenceGroundingError(ValueError):
    """One or more model citations are missing, unauthorized, or ungrounded."""

    def __init__(self, violations: list[str]) -> None:
        self.violations = tuple(violations)
        super().__init__("evidence grounding validation failed")


class InvalidTenantTaxonomy(ValueError):
    """The tenant's configured intent taxonomy is empty or malformed."""


class UnknownIntentTypes(ValueError):
    """The output contains intent codes outside the tenant's configured taxonomy."""

    def __init__(self, intent_types: list[str]) -> None:
        self.intent_types = tuple(intent_types)
        super().__init__("output contains intent types outside tenant taxonomy")


def validate_tenant_taxonomy(
    output: CommunicationIntelligenceOutput,
    allowed_intents: set[str] | frozenset[str],
) -> None:
    """Ensure model intent labels belong to the authorized tenant taxonomy."""
    try:
        for value in allowed_intents:
            _INTENT_CODE_ADAPTER.validate_python(value)
    except ValidationError as exc:
        raise InvalidTenantTaxonomy("tenant taxonomy must contain valid intent codes") from exc
    if not allowed_intents:
        raise InvalidTenantTaxonomy("tenant taxonomy must contain valid intent codes")
    unknown = sorted({intent.type for intent in output.intents} - allowed_intents)
    if unknown:
        raise UnknownIntentTypes(unknown)


def _normalize_evidence_text(value: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFC", value).replace("\r\n", "\n").replace("\r", "\n")


def _evidence_references(
    output: CommunicationIntelligenceOutput,
) -> list[tuple[str, EvidenceReference]]:
    references = [
        (f"understanding.urgency_signals[{index}]", evidence)
        for index, evidence in enumerate(output.understanding.urgency_signals)
    ]
    for intent_index, intent in enumerate(output.intents):
        references.extend(
            (f"intents[{intent_index}].evidence[{evidence_index}]", evidence)
            for evidence_index, evidence in enumerate(intent.evidence)
        )
    return references


def validate_evidence_grounding(
    output: CommunicationIntelligenceOutput,
    sources: list[GroundingSource],
    *,
    organization_id: UUID,
    communication_id: UUID,
    additional_outputs: list[BaseModel] | None = None,
) -> None:
    """Require each model quote to match a source retrieved for this tenant.

    Error details name fields and failure kinds only; they never include message
    text, retrieved content, or the model's quote.
    """
    if output.communication_id != communication_id:
        raise EvidenceGroundingError(["output_communication_id_mismatch"])
    if any(source.organization_id != organization_id for source in sources):
        raise EvidenceGroundingError(["source_set_contains_another_tenant"])

    source_index: dict[tuple[str, UUID], GroundingSource] = {}
    for source in sources:
        key = (source.source_type, source.source_id)
        if key in source_index:
            raise EvidenceGroundingError(["source_set_contains_duplicate_ids"])
        source_index[key] = source

    def collect_references(value: object, path: str) -> list[tuple[str, EvidenceReference]]:
        if isinstance(value, EvidenceReference):
            return [(path, value)]
        if isinstance(value, BaseModel):
            references: list[tuple[str, EvidenceReference]] = []
            for field_name in type(value).model_fields:
                references.extend(
                    collect_references(getattr(value, field_name), f"{path}.{field_name}")
                )
            return references
        if isinstance(value, dict):
            return [
                reference
                for key, nested in value.items()
                for reference in collect_references(nested, f"{path}.{key}")
            ]
        if isinstance(value, (list, tuple)):
            return [
                reference
                for index, nested in enumerate(value)
                for reference in collect_references(nested, f"{path}[{index}]")
            ]
        return []

    outputs: list[BaseModel] = [output, *(additional_outputs or [])]
    references = [
        reference
        for index, model in enumerate(outputs)
        for reference in collect_references(model, f"outputs[{index}]")
    ]
    violations: list[str] = []
    for path, evidence in references:
        grounding_source = source_index.get((evidence.source_type, evidence.source_id))
        if grounding_source is None:
            violations.append(f"{path}:source_not_in_run")
        elif _normalize_evidence_text(evidence.quote) not in _normalize_evidence_text(
            grounding_source.text
        ):
            violations.append(f"{path}:quote_not_in_source")
    if violations:
        raise EvidenceGroundingError(violations)
