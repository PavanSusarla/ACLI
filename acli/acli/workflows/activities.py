"""Tenant-scoped Temporal activities for communication processing."""

import unicodedata
from datetime import datetime, timedelta
from uuid import UUID

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from temporalio import activity
from temporalio.exceptions import ApplicationError

from acli.core.config import get_settings
from acli.core.tenancy import clear_tenant, set_tenant
from acli.db.base import utc_now
from acli.db.models.communications import Communication
from acli.db.models.organizations import Organization
from acli.db.models.processing_runs import ProcessingRun
from acli.db.models.teams import Team
from acli.db.models.work_items import Assignment, SLARecord, WorkItemStatusHistory
from acli.db.session import get_session
from acli.decision_engine.tenant_policy import TenantDecisionPolicy
from acli.intelligence.decisions import build_work_item_decisions
from acli.intelligence.graph import analyze_communication
from acli.intelligence.provider import StructuredProvider
from acli.intelligence.schemas import EvidenceGroundingError, UnknownIntentTypes
from acli.outbox.service import add_outbox_event
from acli.work_management.service import persist_work_item_proposals
from acli.workflows.schemas import CommunicationWorkflowInput, PreprocessResult


def normalize_plain_text(text: str) -> str:
    """Normalize Unicode and line endings while preserving message wording."""
    normalized = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    collapsed: list[str] = []
    blank_lines = 0
    for line in lines:
        if line.strip():
            blank_lines = 0
            collapsed.append(line)
        elif blank_lines < 2:
            blank_lines += 1
            collapsed.append("")
    return "\n".join(collapsed).strip()


@activity.defn(name="preprocess_communication")
async def preprocess_communication(input: CommunicationWorkflowInput) -> PreprocessResult:
    """Normalize the stored message once without changing its raw payload."""
    try:
        organization_id = UUID(input.organization_id)
        communication_id = UUID(input.communication_id)
    except ValueError as exc:
        raise ApplicationError(
            "Invalid tenant or communication identifier", non_retryable=True
        ) from exc
    set_tenant(str(organization_id))
    try:
        async for session in get_session():
            communication = await session.get(Communication, communication_id)
            if communication is None or communication.organization_id != organization_id:
                raise ApplicationError("Communication not found in tenant", non_retryable=True)
            if communication.processing_status == "preprocessed":
                return PreprocessResult(
                    communication_id=str(communication.id),
                    status=communication.processing_status,
                    normalized_characters=len(communication.normalized or ""),
                )
            if communication.processing_status not in {"pending", "queued"}:
                raise ApplicationError(
                    "Communication is not eligible for preprocessing", non_retryable=True
                )

            normalized = normalize_plain_text(communication.message_text)
            if not normalized:
                raise ApplicationError("Communication message is empty", non_retryable=True)
            communication.normalized = normalized
            communication.processing_status = "preprocessed"
            await session.commit()
            return PreprocessResult(
                communication_id=str(communication.id),
                status=communication.processing_status,
                normalized_characters=len(normalized),
            )
    finally:
        clear_tenant()
    raise RuntimeError("database session did not yield")


def get_configured_structured_provider() -> StructuredProvider | None:
    """Return no provider while inference is disabled; no vendor is selected yet."""
    settings = get_settings()
    if settings.llm_provider == "disabled":
        return None
    raise RuntimeError(
        "No runtime LLM provider is configured; inject deterministic providers in tests only"
    )


@activity.defn(name="analyze_communication")
async def analyze_communication_activity(input: CommunicationWorkflowInput) -> dict:
    """Run validated intelligence and atomically persist decisions/work items.

    A stable organization/communication/pipeline key makes Temporal retries
    reuse one processing row and one set of tenant-scoped work items.
    """
    try:
        organization_id = UUID(input.organization_id)
        communication_id = UUID(input.communication_id)
    except ValueError as exc:
        raise ApplicationError(
            "Invalid tenant or communication identifier", non_retryable=True
        ) from exc
    try:
        temporal_attempt = activity.info().attempt
    except RuntimeError:
        # Direct activity calls are also used by service integration tests.
        temporal_attempt = 1

    set_tenant(str(organization_id))
    try:
        organization_settings: dict = {}
        source_text = ""
        async for session in get_session():
            organization = await session.get(Organization, organization_id)
            communication = await session.scalar(
                select(Communication).where(
                    Communication.organization_id == organization_id,
                    Communication.id == communication_id,
                )
            )
            if organization is None or communication is None:
                raise ApplicationError("Communication is not visible in tenant", non_retryable=True)
            source_text = communication.normalized or communication.message_text
            organization_settings = organization.settings or {}
        intelligence_settings = organization_settings.get("acli", {}).get("intelligence", {})
        try:
            policy = TenantDecisionPolicy.model_validate(intelligence_settings)
        except PydanticValidationError as exc:
            return await _persist_review_required(
                organization_id,
                communication_id,
                input.pipeline_version,
                reason="tenant_policy_invalid",
                error=exc,
            )

        # Reserve/update the one durable run before any provider call.
        set_tenant(str(organization_id))
        async for session in get_session():
            statement = (
                insert(ProcessingRun)
                .values(
                    organization_id=organization_id,
                    communication_id=communication_id,
                    pipeline_version=input.pipeline_version,
                    status="pending",
                )
                .on_conflict_do_nothing(
                    index_elements=[
                        ProcessingRun.organization_id,
                        ProcessingRun.communication_id,
                        ProcessingRun.pipeline_version,
                    ]
                )
            )
            await session.execute(statement)
            run = await session.scalar(
                select(ProcessingRun)
                .where(
                    ProcessingRun.organization_id == organization_id,
                    ProcessingRun.communication_id == communication_id,
                    ProcessingRun.pipeline_version == input.pipeline_version,
                )
                .with_for_update()
            )
            if run is None:
                raise RuntimeError("processing run could not be reserved")
            if run.status in {"succeeded", "review_required"} and run.result is not None:
                return run.result
            if (
                run.status == "running"
                and run.started_at is not None
                and run.started_at > utc_now() - timedelta(minutes=3)
                and temporal_attempt == 1
            ):
                raise ApplicationError("Processing run is already active", type="RunAlreadyActive")
            run.status = "running"
            run.attempt_count += 1
            run.started_at = utc_now()
            run.error_code = None
            run.completed_at = None
            await session.commit()

        provider = get_configured_structured_provider()
        if provider is None:
            return await _persist_review_required(
                organization_id,
                communication_id,
                input.pipeline_version,
                reason="inference_disabled",
            )

        try:
            analysis = await analyze_communication(
                provider=provider,
                organization_id=organization_id,
                communication_id=communication_id,
                source_text=source_text,
                allowed_intents=policy.allowed_intents,
            )
        except (PydanticValidationError, EvidenceGroundingError, UnknownIntentTypes) as exc:
            return await _persist_review_required(
                organization_id,
                communication_id,
                input.pipeline_version,
                reason="structured_output_validation_failed",
                error=exc,
            )

        decision_result, decisions = build_work_item_decisions(
            analysis,
            policy,
            organization_id=organization_id,
            communication_id=communication_id,
            now=utc_now(),
        )
        proposals = list(decision_result.proposals)
        decision_by_position = {item["intent_position"]: item for item in decisions}

        set_tenant(str(organization_id))
        async for session in get_session():
            run = await session.scalar(
                select(ProcessingRun)
                .where(
                    ProcessingRun.organization_id == organization_id,
                    ProcessingRun.communication_id == communication_id,
                    ProcessingRun.pipeline_version == input.pipeline_version,
                )
                .with_for_update()
            )
            communication = await session.scalar(
                select(Communication).where(
                    Communication.organization_id == organization_id,
                    Communication.id == communication_id,
                )
            )
            if run is None or communication is None:
                raise RuntimeError("reserved processing records disappeared")
            if run.status in {"succeeded", "review_required"} and run.result is not None:
                return run.result

            configured_team_ids = {
                UUID(item["team_id"]) for item in decisions if item.get("team_id") is not None
            }
            visible_team_ids = (
                set(
                    (
                        await session.scalars(
                            select(Team.id).where(
                                Team.organization_id == organization_id,
                                Team.id.in_(configured_team_ids),
                            )
                        )
                    ).all()
                )
                if configured_team_ids
                else set()
            )

            invalid_team_positions = {
                item["intent_position"]
                for item in decisions
                if item.get("team_id") is not None and UUID(item["team_id"]) not in visible_team_ids
            }
            for index, proposal in enumerate(proposals):
                decision = decision_by_position[proposal.intent_position]
                if proposal.intent_position in invalid_team_positions:
                    decision["team_id"] = None
                    decision["review_reasons"] = sorted(
                        set(decision["review_reasons"] + ["routing_team_not_in_tenant"])
                    )
                    evidence = list(proposal.evidence)
                    evidence[-1] = {"decision": {**evidence[-1]["decision"], **decision}}
                    proposals[index] = proposal.model_copy(
                        update={
                            "requires_human_review": True,
                            "evidence": evidence,
                        }
                    )

            persisted = await persist_work_item_proposals(
                session,
                organization_id=organization_id,
                communication_id=communication_id,
                proposals=proposals,
            )
            work_item_ids: list[str] = []
            for proposal, result in zip(proposals, persisted, strict=True):
                work_item_ids.append(str(result.work_item_id))
                if not result.created:
                    continue
                session.add(
                    WorkItemStatusHistory(
                        organization_id=organization_id,
                        work_item_id=result.work_item_id,
                        from_status=None,
                        to_status="NEW",
                        actor_membership_id=None,
                        reason="Created by tenant-configured deterministic processing",
                    )
                )
                add_outbox_event(
                    session,
                    communication_id=communication_id,
                    event_type="work_item.created",
                    payload={
                        "work_item_id": str(result.work_item_id),
                        "communication_id": str(communication_id),
                        "status": "NEW",
                        "row_version": 1,
                    },
                )
                decision = decision_by_position[proposal.intent_position]
                raw_team_id = decision.get("team_id")
                if raw_team_id is not None:
                    session.add(
                        Assignment(
                            organization_id=organization_id,
                            work_item_id=result.work_item_id,
                            team_id=UUID(raw_team_id),
                            assignee_membership_id=None,
                            assigned_by_membership_id=None,
                            active=True,
                            override_reason="Tenant routing policy",
                        )
                    )
                if proposal.priority and policy.sla:
                    deadlines = decision.get("sla_deadlines")
                    if deadlines:
                        for kind, due_key in (
                            ("first_response", "first_response_at"),
                            ("resolution", "resolution_at"),
                            ("escalation", "escalation_at"),
                        ):
                            session.add(
                                SLARecord(
                                    organization_id=organization_id,
                                    work_item_id=result.work_item_id,
                                    kind=kind,
                                    due_at=datetime.fromisoformat(deadlines[due_key]),
                                )
                            )

            all_review_reasons = sorted(
                {reason for decision in decisions for reason in decision["review_reasons"]}
                | set(analysis.get("review_reasons", []))
            )
            result_data = {
                **analysis,
                "decisions": decisions,
                "work_item_ids": work_item_ids,
                "review_reasons": all_review_reasons,
            }
            provider_calls = analysis.get("provider_calls", [])
            run.provider = provider_calls[0]["provider"] if provider_calls else "disabled"
            models = sorted({call["model"] for call in provider_calls})
            run.model = models[0] if len(models) == 1 else ("multiple" if models else None)
            run.prompt_version = analysis.get("prompt_version")
            run.schema_version = "1.0"
            run.result = result_data
            run.review_reasons = all_review_reasons
            run.input_tokens = sum(call["input_tokens"] or 0 for call in provider_calls) or None
            run.output_tokens = sum(call["output_tokens"] or 0 for call in provider_calls) or None
            run.latency_ms = sum(call["latency_ms"] for call in provider_calls)
            run.status = "review_required" if all_review_reasons else "succeeded"
            run.completed_at = utc_now()
            result_data["status"] = run.status
            communication.processing_status = (
                "review_required" if all_review_reasons else "processed"
            )
            await session.commit()
            return result_data
        raise RuntimeError("analysis persistence session did not yield")
    except ApplicationError:
        raise
    except Exception as exc:
        await _mark_processing_failed(
            organization_id,
            communication_id,
            input.pipeline_version,
            error_code=type(exc).__name__,
        )
        raise
    finally:
        clear_tenant()


async def _persist_review_required(
    organization_id: UUID,
    communication_id: UUID,
    pipeline_version: str,
    *,
    reason: str,
    error: Exception | None = None,
) -> dict:
    """Commit a safe review state without exposing or storing exception text."""
    set_tenant(str(organization_id))
    try:
        async for session in get_session():
            await session.execute(
                insert(ProcessingRun)
                .values(
                    organization_id=organization_id,
                    communication_id=communication_id,
                    pipeline_version=pipeline_version,
                    status="pending",
                )
                .on_conflict_do_nothing(
                    index_elements=[
                        ProcessingRun.organization_id,
                        ProcessingRun.communication_id,
                        ProcessingRun.pipeline_version,
                    ]
                )
            )
            run = await session.scalar(
                select(ProcessingRun)
                .where(
                    ProcessingRun.organization_id == organization_id,
                    ProcessingRun.communication_id == communication_id,
                    ProcessingRun.pipeline_version == pipeline_version,
                )
                .with_for_update()
            )
            communication = await session.scalar(
                select(Communication).where(
                    Communication.organization_id == organization_id,
                    Communication.id == communication_id,
                )
            )
            if run is None or communication is None:
                raise RuntimeError("review processing records are unavailable")
            if run.status in {"succeeded", "review_required"} and run.result is not None:
                return run.result
            result = {"status": "review_required", "review_reasons": [reason]}
            run.status = "review_required"
            run.review_reasons = [reason]
            run.result = result
            run.error_code = type(error).__name__ if error else None
            run.completed_at = utc_now()
            communication.processing_status = "review_required"
            await session.commit()
            return result
        raise RuntimeError("review persistence session did not yield")
    finally:
        clear_tenant()


async def _mark_processing_failed(
    organization_id: UUID,
    communication_id: UUID,
    pipeline_version: str,
    *,
    error_code: str,
) -> None:
    """Record a retryable error without logging customer data or provider text."""
    set_tenant(str(organization_id))
    try:
        async for session in get_session():
            run = await session.scalar(
                select(ProcessingRun).where(
                    ProcessingRun.organization_id == organization_id,
                    ProcessingRun.communication_id == communication_id,
                    ProcessingRun.pipeline_version == pipeline_version,
                )
            )
            if run is not None and run.status == "running":
                run.status = "failed"
                run.error_code = error_code[:64]
                run.completed_at = utc_now()
                await session.commit()
    finally:
        clear_tenant()
