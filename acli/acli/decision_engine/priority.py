"""Priority resolution from explicit, tenant-owned deterministic rules."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Priority = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]


class PriorityRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    required_signals: frozenset[str] = Field(min_length=1)
    priority: Priority


class PriorityPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    rules: tuple[PriorityRule, ...] = Field(min_length=1)
    fallback: Priority | None = None


def resolve_priority(signals: set[str] | frozenset[str], policy: PriorityPolicy) -> Priority | None:
    """Return the first configured matching rule; missing policy means review."""
    for rule in policy.rules:
        if rule.required_signals.issubset(signals):
            return rule.priority
    return policy.fallback
