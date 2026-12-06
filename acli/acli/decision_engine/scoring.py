"""Tenant-configured deterministic lead scoring.

The AI supplies verified facts; this module accepts bounded factor points from
tenant rules and computes the score. It never turns an unknown into a negative.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

FactorName = Literal[
    "requirement_clarity",
    "budget_information",
    "buying_intent",
    "timeline",
    "company_fit",
    "engagement",
]
DEFAULT_MAX_POINTS: dict[FactorName, int] = {
    "requirement_clarity": 20,
    "budget_information": 20,
    "buying_intent": 20,
    "timeline": 15,
    "company_fit": 15,
    "engagement": 10,
}


class ScoringPolicy(BaseModel):
    """Explicit tenant scoring weights and unknown baselines."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_points: dict[FactorName, int] = Field(default_factory=lambda: DEFAULT_MAX_POINTS.copy())
    unknown_points: dict[FactorName, int]

    @model_validator(mode="after")
    def validate_policy(self) -> "ScoringPolicy":
        if set(self.max_points) != set(DEFAULT_MAX_POINTS):
            raise ValueError("scoring policy must configure all six factors")
        if set(self.unknown_points) != set(DEFAULT_MAX_POINTS):
            raise ValueError("unknown baseline must configure all six factors")
        if any(points <= 0 for points in self.max_points.values()):
            raise ValueError("factor maximums must be positive")
        if sum(self.max_points.values()) != 100:
            raise ValueError("factor maximums must sum to 100")
        for name, points in self.unknown_points.items():
            if points < 0 or points > self.max_points[name]:
                raise ValueError(f"unknown baseline for {name} must fit its factor range")
        return self


class FactorInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    known: bool
    points: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_known_value(self) -> "FactorInput":
        if self.known != (self.points is not None):
            raise ValueError("known factors require points; unknown factors must omit points")
        return self


class ScoreFactor(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    factor: FactorName
    points: int = Field(ge=0)
    max_points: int = Field(gt=0)
    known: bool


class LeadScore(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    total: int = Field(ge=0, le=100)
    factors: tuple[ScoreFactor, ...] = Field(min_length=6, max_length=6)


def calculate_lead_score(facts: dict[FactorName, FactorInput], policy: ScoringPolicy) -> LeadScore:
    """Calculate a 0-100 score under the supplied tenant policy."""
    if set(facts) != set(policy.max_points):
        raise ValueError("all six scoring factors must be present")
    factors: list[ScoreFactor] = []
    for name, maximum in policy.max_points.items():
        fact = facts[name]
        points = fact.points if fact.known else policy.unknown_points[name]
        assert points is not None
        if points > maximum:
            raise ValueError(f"points for {name} exceed configured maximum")
        factors.append(
            ScoreFactor(factor=name, points=points, max_points=maximum, known=fact.known)
        )
    return LeadScore(total=sum(factor.points for factor in factors), factors=tuple(factors))
