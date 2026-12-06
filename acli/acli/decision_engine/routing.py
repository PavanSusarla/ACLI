"""Tenant-configured intent routing; there is no implicit default team."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RoutingPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    team_by_intent: dict[str, UUID] = Field(min_length=1)


def route_intent(intent: str, policy: RoutingPolicy) -> UUID | None:
    """Return the configured team UUID; unknown intents are sent to review."""
    return policy.team_by_intent.get(intent)
