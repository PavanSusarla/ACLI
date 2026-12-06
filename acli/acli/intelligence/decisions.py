"""Apply tenant rules to validated intelligence without model-owned decisions."""

from datetime import datetime
from typing import Any
from uuid import UUID

from acli.decision_engine.priority import resolve_priority
from acli.decision_engine.routing import route_intent
from acli.decision_engine.sla import calculate_sla_deadlines
from acli.decision_engine.tenant_policy import TenantDecisionPolicy, score_lead
from acli.decision_engine.work_items import (
    WorkItemGenerationResult,
    WorkItemProposal,
    generate_work_item_proposals,
)
from acli.intelligence.schemas import (
    CommunicationIntelligenceOutput,
    GeneralSpecialistOutput,
    LeadSpecialistOutput,
)


def build_work_item_decisions(
    analysis: dict[str, Any],
    policy: TenantDecisionPolicy,
    *,
    organization_id: UUID,
    communication_id: UUID,
    now: datetime,
) -> tuple[WorkItemGenerationResult, list[dict[str, Any]]]:
    """Score, prioritize and route every intent using the tenant's saved rules."""
    envelope = CommunicationIntelligenceOutput.model_validate(analysis["envelope"])
    specialist_by_position = {
        result["intent_position"]: result for result in analysis["specialists"]
    }
    generated = generate_work_item_proposals(
        organization_id=organization_id,
        communication_id=communication_id,
        intents=envelope.intents,
        tenant_type_overrides=None,
    )
    decisions: list[dict[str, Any]] = []
    proposals_by_position: dict[int, WorkItemProposal] = {}
    for proposal in generated.proposals:
        intent = envelope.intents[proposal.intent_position]
        specialist = specialist_by_position[proposal.intent_position]
        output_data = specialist["output"]
        if specialist["task"] == "lead":
            lead_details = LeadSpecialistOutput.model_validate(output_data)
            score, qualification = score_lead(
                lead_details,
                envelope.understanding,
                policy.lead_scoring,
                qualification_threshold=policy.qualification_threshold,
            )
            title = (
                lead_details.company_name.value
                if lead_details.company_name
                else (
                    lead_details.requirements[0].value
                    if lead_details.requirements
                    else "New sales lead"
                )
            )
            description = lead_details.requirements[0].value if lead_details.requirements else None
            score_result = score.model_dump(mode="json") if score else None
            qualification_result = (
                {
                    "status": qualification.status,
                    "threshold": qualification.threshold,
                }
                if qualification
                else None
            )
        else:
            general_details = GeneralSpecialistOutput.model_validate(output_data)
            title = general_details.summary.value
            description = general_details.summary.value
            score_result = None
            qualification_result = None

        signals = {intent.type}
        if envelope.understanding.urgency_signals:
            signals.add("urgency_signal")
        if envelope.understanding.contains_sensitive_data:
            signals.add("sensitive_data")
        priority = resolve_priority(signals, policy.priority) if policy.priority else None
        team_id = route_intent(intent.type, policy.routing) if policy.routing else None

        reasons = list(analysis.get("review_reasons", []))
        if specialist["task"] == "triage":
            reasons.append(f"unsupported_intent:{intent.type}")
        if policy.priority is None or priority is None:
            reasons.append("priority_policy_unconfigured")
        if policy.routing is None or team_id is None:
            reasons.append("routing_policy_unconfigured")
        if intent.type == "NEW_SALES_LEAD" and policy.lead_scoring is None:
            reasons.append("lead_scoring_policy_unconfigured")
        reasons = sorted(set(reasons))

        score_evidence = {
            "score": score_result,
            "qualification": qualification_result,
            "priority": priority,
            "team_id": str(team_id) if team_id else None,
            "review_reasons": reasons,
        }
        evidence = [output_data, {"decision": score_evidence}]
        proposals_by_position[proposal.intent_position] = proposal.model_copy(
            update={
                "title": title[:255],
                "description": description[:20_000] if description else None,
                "priority": priority,
                "requires_human_review": bool(reasons),
                "evidence": evidence,
            }
        )

        sla_deadlines = None
        if priority and policy.sla:
            sla_deadlines = calculate_sla_deadlines(priority, policy.sla, started_at=now)
        decisions.append(
            {
                "intent_position": proposal.intent_position,
                "intent_type": intent.type,
                **score_evidence,
                "sla_deadlines": (
                    {
                        "first_response_at": sla_deadlines.first_response_at.isoformat(),
                        "resolution_at": sla_deadlines.resolution_at.isoformat(),
                        "escalation_at": sla_deadlines.escalation_at.isoformat(),
                    }
                    if sla_deadlines
                    else None
                ),
            }
        )
    enriched = generated.model_copy(
        update={
            "proposals": tuple(
                proposals_by_position[proposal.intent_position] for proposal in generated.proposals
            )
        }
    )
    return enriched, decisions
