"""Explicit tenant SLA durations; values are wall-clock seconds in v1."""

from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from acli.decision_engine.priority import Priority

SLAKind = Literal["first_response", "resolution", "escalation"]


class SLATargets(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    first_response_seconds: int = Field(gt=0)
    resolution_seconds: int = Field(gt=0)
    escalation_seconds: int = Field(gt=0)


class SLAPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    targets_by_priority: dict[Priority, SLATargets] = Field(min_length=1)


class SLADeadlines(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    first_response_at: datetime
    resolution_at: datetime
    escalation_at: datetime


def calculate_sla_deadlines(
    priority: Priority, policy: SLAPolicy, *, started_at: datetime
) -> SLADeadlines:
    """Compute deadlines only when an explicit tenant target exists.

    This v1 helper uses elapsed wall-clock durations. Business-hour calendars,
    holidays, pause/resume accounting, and contractual overrides require the
    later tenant configuration and workflow implementation.
    """
    targets = policy.targets_by_priority.get(priority)
    if targets is None:
        raise ValueError(f"tenant has no SLA targets configured for {priority}")
    if started_at.tzinfo is None or started_at.utcoffset() is None:
        raise ValueError("started_at must be timezone-aware")
    started_utc = started_at.astimezone(timezone.utc)
    return SLADeadlines(
        first_response_at=started_utc + timedelta(seconds=targets.first_response_seconds),
        resolution_at=started_utc + timedelta(seconds=targets.resolution_seconds),
        escalation_at=started_utc + timedelta(seconds=targets.escalation_seconds),
    )
