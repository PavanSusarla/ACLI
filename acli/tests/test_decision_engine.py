from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from acli.decision_engine.priority import PriorityPolicy, PriorityRule, resolve_priority
from acli.decision_engine.qualification import qualify_lead
from acli.decision_engine.routing import RoutingPolicy, route_intent
from acli.decision_engine.scoring import (
    DEFAULT_MAX_POINTS,
    FactorInput,
    ScoringPolicy,
    calculate_lead_score,
)
from acli.decision_engine.sla import SLAPolicy, SLATargets, calculate_sla_deadlines
from acli.decision_engine.work_items import generate_work_item_proposals, work_item_idempotency_key
from acli.intelligence.schemas import DetectedIntent, EvidenceReference


def _policy() -> ScoringPolicy:
    return ScoringPolicy(unknown_points=dict.fromkeys(DEFAULT_MAX_POINTS, 0))


def test_scoring_uses_configured_unknown_baseline_without_negative_evidence():
    facts = {name: FactorInput(known=False) for name in DEFAULT_MAX_POINTS}
    score = calculate_lead_score(facts, _policy())
    assert score.total == 0
    assert all(not factor.known for factor in score.factors)

    facts["budget_information"] = FactorInput(known=False)
    policy = ScoringPolicy(
        unknown_points={**dict.fromkeys(DEFAULT_MAX_POINTS, 0), "budget_information": 5}
    )
    score_with_neutral_baseline = calculate_lead_score(facts, policy)
    assert score_with_neutral_baseline.total == 5


def test_scoring_rejects_missing_factors_and_points_over_tenant_maximum():
    facts = {name: FactorInput(known=False) for name in DEFAULT_MAX_POINTS}
    del facts["timeline"]
    with pytest.raises(ValueError, match="all six"):
        calculate_lead_score(facts, _policy())

    facts["timeline"] = FactorInput(known=True, points=16)
    with pytest.raises(ValueError, match="exceed"):
        calculate_lead_score(facts, _policy())


def test_scoring_policy_requires_all_unknown_baselines_and_valid_weights():
    with pytest.raises(ValidationError):
        ScoringPolicy(unknown_points={})
    with pytest.raises(ValidationError, match="sum to 100"):
        ScoringPolicy(
            max_points={**DEFAULT_MAX_POINTS, "engagement": 9},
            unknown_points=dict.fromkeys(DEFAULT_MAX_POINTS, 0),
        )


@pytest.mark.parametrize(
    ("score", "threshold", "expected"),
    [(65, None, "UNSCORED"), (64, 65, "UNQUALIFIED"), (65, 65, "QUALIFIED")],
)
def test_qualification_uses_threshold_only_when_configured(score, threshold, expected):
    assert qualify_lead(score, threshold).status == expected


def test_priority_is_tenant_policy_ordered_and_unmatched_goes_to_review():
    policy = PriorityPolicy(
        rules=(
            PriorityRule(required_signals={"customer_outage"}, priority="CRITICAL"),
            PriorityRule(required_signals={"complaint"}, priority="HIGH"),
        )
    )
    assert resolve_priority({"complaint", "customer_outage"}, policy) == "CRITICAL"
    assert resolve_priority({"unknown"}, policy) is None


def test_routing_requires_an_explicit_configured_team():
    team_id = uuid4()
    policy = RoutingPolicy(team_by_intent={"CUSTOMER_SUPPORT": team_id})
    assert route_intent("CUSTOMER_SUPPORT", policy) == team_id
    assert route_intent("UNCONFIGURED_INTENT", policy) is None


def test_sla_deadlines_are_utc_and_require_timezone_aware_input():
    policy = SLAPolicy(
        targets_by_priority={
            "HIGH": SLATargets(
                first_response_seconds=600,
                resolution_seconds=7200,
                escalation_seconds=1800,
            )
        }
    )
    start = datetime(2026, 1, 1, 10, tzinfo=timezone.utc)
    deadlines = calculate_sla_deadlines("HIGH", policy, started_at=start)
    assert deadlines.first_response_at == datetime(2026, 1, 1, 10, 10, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="timezone-aware"):
        calculate_sla_deadlines("HIGH", policy, started_at=datetime(2026, 1, 1, 10))
    with pytest.raises(ValueError, match="no SLA targets"):
        calculate_sla_deadlines("LOW", policy, started_at=start)


def test_work_item_proposals_are_multi_intent_and_retry_safe():
    organization_id, communication_id = uuid4(), uuid4()
    source_id = uuid4()
    intents = [
        DetectedIntent(
            type="NEW_SALES_LEAD",
            confidence=0.9,
            evidence=[
                EvidenceReference(
                    source_type="communication", source_id=source_id, quote="Need a proposal"
                )
            ],
        ),
        DetectedIntent(
            type="BUG_REPORT",
            confidence=0.8,
            evidence=[
                EvidenceReference(
                    source_type="communication", source_id=source_id, quote="Login fails"
                )
            ],
        ),
        DetectedIntent(
            type="SPAM",
            confidence=0.99,
            evidence=[
                EvidenceReference(source_type="communication", source_id=source_id, quote="Buy now")
            ],
        ),
    ]
    first = generate_work_item_proposals(
        organization_id=organization_id,
        communication_id=communication_id,
        intents=intents,
    )
    retry = generate_work_item_proposals(
        organization_id=organization_id,
        communication_id=communication_id,
        intents=intents,
    )
    assert [proposal.item_type for proposal in first.proposals] == ["LEAD", "BUG_REPORT"]
    assert [proposal.idempotency_key for proposal in first.proposals] == [
        proposal.idempotency_key for proposal in retry.proposals
    ]
    assert first.quarantined_intent_positions == (2,)
    assert first.proposals[0].idempotency_key != first.proposals[1].idempotency_key


def test_work_item_key_is_tenant_scoped_and_operation_scoped():
    organization_id, communication_id = uuid4(), uuid4()
    base_key = work_item_idempotency_key(organization_id, communication_id, 0)
    assert base_key != work_item_idempotency_key(uuid4(), communication_id, 0)
    assert base_key != work_item_idempotency_key(
        organization_id, communication_id, 0, operation="reprocess"
    )
