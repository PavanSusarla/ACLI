"""Structured intelligence contracts reject ungrounded and cross-tenant output."""

from uuid import UUID

import pytest
from pydantic import ValidationError

from acli.intelligence.schemas import (
    DEFAULT_INTENT_TYPES,
    CommunicationIntelligenceOutput,
    EvidenceGroundingError,
    GroundingSource,
    InvalidTenantTaxonomy,
    UnknownIntentTypes,
    validate_evidence_grounding,
    validate_tenant_taxonomy,
)

COMMUNICATION_ID = UUID("11111111-1111-1111-1111-111111111111")
ORGANIZATION_ID = UUID("22222222-2222-2222-2222-222222222222")
RETRIEVED_ID = UUID("33333333-3333-3333-3333-333333333333")


def _output(**overrides) -> CommunicationIntelligenceOutput:
    document = {
        "communication_id": str(COMMUNICATION_ID),
        "schema_version": "1.0",
        "understanding": {
            "language": "en",
            "customer_type": "EXISTING_CUSTOMER",
            "is_follow_up": False,
            "sentiment": "NEUTRAL",
            "urgency_signals": [],
            "contains_sensitive_data": False,
        },
        "intents": [
            {
                "type": "CUSTOMER_SUPPORT",
                "confidence": 0.9,
                "evidence": [
                    {
                        "source_type": "communication",
                        "source_id": str(COMMUNICATION_ID),
                        "quote": "Dashboard is failing",
                    }
                ],
            }
        ],
        "missing_fields": ["product_version"],
        "requires_human_review": False,
    }
    document.update(overrides)
    return CommunicationIntelligenceOutput.model_validate(document)


def test_schema_accepts_multiple_intents_and_tenant_specific_taxonomy():
    output = _output(
        intents=[
            {
                "type": "CUSTOMER_SUPPORT",
                "confidence": 0.9,
                "evidence": [
                    {
                        "source_type": "communication",
                        "source_id": str(COMMUNICATION_ID),
                        "quote": "Dashboard is failing",
                    }
                ],
            },
            {
                "type": "TENANT_CUSTOM_INTENT",
                "confidence": 0.7,
                "evidence": [
                    {
                        "source_type": "communication",
                        "source_id": str(COMMUNICATION_ID),
                        "quote": "Dashboard is failing",
                    }
                ],
            },
        ]
    )

    validate_tenant_taxonomy(output, DEFAULT_INTENT_TYPES | {"TENANT_CUSTOM_INTENT"})


def test_schema_rejects_out_of_range_confidence_and_extra_fields():
    invalid = {
        "type": "CUSTOMER_SUPPORT",
        "confidence": 1.01,
        "evidence": [
            {
                "source_type": "communication",
                "source_id": str(COMMUNICATION_ID),
                "quote": "Dashboard is failing",
            }
        ],
        "work_item_status": "approved",
    }

    with pytest.raises(ValidationError):
        _output(intents=[invalid])


def test_recommendations_require_a_reviewable_reason():
    with pytest.raises(ValidationError, match="human-review recommendation requires"):
        _output(requires_human_review=True)
    with pytest.raises(ValidationError, match="priority recommendation requires"):
        _output(recommended_priority="HIGH")

    output = _output(
        requires_human_review=True,
        human_review_reasons=["intent_outside_supported_workflows"],
        recommended_priority="HIGH",
        priority_reason="Customer reports a production outage.",
    )
    assert output.requires_human_review is True


def test_taxonomy_rejects_unconfigured_or_malformed_intents():
    output = _output(
        intents=[
            {
                "type": "TENANT_CUSTOM_INTENT",
                "confidence": 0.8,
                "evidence": [
                    {
                        "source_type": "communication",
                        "source_id": str(COMMUNICATION_ID),
                        "quote": "Dashboard is failing",
                    }
                ],
            }
        ]
    )

    with pytest.raises(UnknownIntentTypes):
        validate_tenant_taxonomy(output, DEFAULT_INTENT_TYPES)
    with pytest.raises(InvalidTenantTaxonomy):
        validate_tenant_taxonomy(output, {"invalid intent"})


def test_grounding_requires_source_and_exact_quote():
    output = _output()
    source = GroundingSource(
        source_type="communication",
        source_id=COMMUNICATION_ID,
        organization_id=ORGANIZATION_ID,
        text="Customer says: Dashboard is failing today.",
    )

    validate_evidence_grounding(
        output,
        [source],
        organization_id=ORGANIZATION_ID,
        communication_id=COMMUNICATION_ID,
    )
    with pytest.raises(EvidenceGroundingError) as error:
        validate_evidence_grounding(
            _output(
                intents=[
                    {
                        "type": "CUSTOMER_SUPPORT",
                        "confidence": 0.9,
                        "evidence": [
                            {
                                "source_type": "communication",
                                "source_id": str(COMMUNICATION_ID),
                                "quote": "invented content",
                            }
                        ],
                    }
                ]
            ),
            [source],
            organization_id=ORGANIZATION_ID,
            communication_id=COMMUNICATION_ID,
        )
    assert "quote_not_in_source" in error.value.violations[0]
    assert "invented content" not in str(error.value)


def test_grounding_rejects_cross_tenant_or_unretrieved_sources():
    output = _output()
    source = GroundingSource(
        source_type="communication",
        source_id=COMMUNICATION_ID,
        organization_id=UUID("44444444-4444-4444-4444-444444444444"),
        text="Dashboard is failing",
    )

    with pytest.raises(EvidenceGroundingError) as error:
        validate_evidence_grounding(
            output,
            [source],
            organization_id=ORGANIZATION_ID,
            communication_id=COMMUNICATION_ID,
        )
    assert error.value.violations == ("source_set_contains_another_tenant",)

    with pytest.raises(EvidenceGroundingError) as error:
        validate_evidence_grounding(
            output,
            [],
            organization_id=ORGANIZATION_ID,
            communication_id=COMMUNICATION_ID,
        )
    assert error.value.violations[0].endswith(":source_not_in_run")


def test_grounding_rejects_output_for_another_communication():
    output = _output()
    source = GroundingSource(
        source_type="communication",
        source_id=COMMUNICATION_ID,
        organization_id=ORGANIZATION_ID,
        text="Dashboard is failing",
    )

    with pytest.raises(EvidenceGroundingError) as error:
        validate_evidence_grounding(
            output,
            [source],
            organization_id=ORGANIZATION_ID,
            communication_id=UUID("55555555-5555-5555-5555-555555555555"),
        )
    assert error.value.violations == ("output_communication_id_mismatch",)
