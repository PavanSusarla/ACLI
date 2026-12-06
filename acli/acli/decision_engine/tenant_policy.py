"""Tenant-supplied deterministic scoring, priority, routing, and SLA rules."""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from acli.decision_engine.priority import PriorityPolicy
from acli.decision_engine.qualification import QualificationResult, qualify_lead
from acli.decision_engine.routing import RoutingPolicy
from acli.decision_engine.scoring import (
    DEFAULT_MAX_POINTS,
    FactorInput,
    FactorName,
    LeadScore,
    ScoringPolicy,
    calculate_lead_score,
)
from acli.decision_engine.sla import SLAPolicy
from acli.intelligence.schemas import LeadSpecialistOutput, MessageUnderstanding


class LeadScoringRules(BaseModel):
    """Explicit signal-to-point mappings; unconfigured signals remain UNKNOWN."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    unknown_points: dict[FactorName, int]
    points_by_signal: dict[FactorName, dict[str, int]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_factor_policy(self) -> "LeadScoringRules":
        if set(self.unknown_points) != set(DEFAULT_MAX_POINTS):
            raise ValueError("unknown_points must define all six lead factors")
        for factor, points_by_signal in self.points_by_signal.items():
            maximum = DEFAULT_MAX_POINTS[factor]
            if any(points < 0 or points > maximum for points in points_by_signal.values()):
                raise ValueError(f"points for {factor} must fit its configured factor maximum")
        ScoringPolicy(unknown_points=self.unknown_points)
        return self


class TenantDecisionPolicy(BaseModel):
    """No priority, routing, score or SLA is invented when tenant rules are absent."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    allowed_intents: set[str] = Field(
        default_factory=lambda: {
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
    lead_scoring: LeadScoringRules | None = None
    qualification_threshold: int | None = Field(default=None, ge=0, le=100)
    priority: PriorityPolicy | None = None
    routing: RoutingPolicy | None = None
    sla: SLAPolicy | None = None


def score_lead(
    extraction: LeadSpecialistOutput,
    understanding: MessageUnderstanding,
    rules: LeadScoringRules | None,
    *,
    qualification_threshold: int | None,
) -> tuple[LeadScore | None, QualificationResult | None]:
    """Apply tenant point rules to extracted signals; never accept an AI score."""
    if rules is None:
        return None, None

    signals = {
        "requirement_clarity": "requirements_extracted" if extraction.requirements else None,
        "budget_information": extraction.budget.status,
        "buying_intent": extraction.buying_intent.value if extraction.buying_intent else None,
        "timeline": extraction.timeline.status,
        # Company name alone cannot prove company fit; this remains unknown.
        "company_fit": None,
        "engagement": "follow_up" if understanding.is_follow_up else "initial",
    }
    factor_inputs: dict[FactorName, FactorInput] = {}
    for factor in DEFAULT_MAX_POINTS:
        signal = signals[factor]
        points = rules.points_by_signal.get(factor, {}).get(signal or "")
        factor_inputs[factor] = (
            FactorInput(known=True, points=points)
            if points is not None
            else FactorInput(known=False)
        )
    score = calculate_lead_score(
        factor_inputs,
        ScoringPolicy(unknown_points=rules.unknown_points),
    )
    return score, qualify_lead(score.total, qualification_threshold)
