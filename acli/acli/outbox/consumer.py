"""Idempotent consumer for published communication events."""

import json
from collections.abc import Mapping
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from temporalio.client import Client
from temporalio.exceptions import WorkflowAlreadyStartedError

from acli.core.tenancy import clear_tenant, set_tenant
from acli.db.base import utc_now
from acli.db.models.approvals import Approval
from acli.db.models.communications import Communication
from acli.db.models.outbox import OutboxEvent
from acli.db.models.work_items import WorkflowExecution, WorkItem
from acli.db.session import get_session
from acli.workflows.approval import (
    APPROVAL_TASK_QUEUE,
    ApprovalWorkflow,
    workflow_id_for_approval,
)
from acli.workflows.communication import (
    COMMUNICATION_TASK_QUEUE,
    CommunicationWorkflowInput,
    ProcessCommunicationWorkflow,
    workflow_id_for_communication,
)
from acli.workflows.schemas import (
    ApprovalDecisionSignal,
    ApprovalWorkflowInput,
    WorkItemLifecycleInput,
    WorkItemStatusSignal,
)
from acli.workflows.work_item import (
    WORK_ITEM_TASK_QUEUE,
    WorkItemLifecycleWorkflow,
    workflow_id_for_work_item,
)


class InvalidQueueEvent(Exception):
    """A message is malformed or does not match its durable outbox record."""


class CommunicationEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    organization_id: UUID
    event_type: str = Field(min_length=1, max_length=100)
    payload: dict


def parse_communication_event(fields: Mapping[str, str]) -> CommunicationEvent:
    """Validate the Redis Stream fields before selecting any tenant context."""
    try:
        payload = json.loads(fields["payload"])
        return CommunicationEvent.model_validate(
            {
                "event_id": fields["event_id"],
                "organization_id": fields["organization_id"],
                "event_type": fields["event_type"],
                "payload": payload,
            }
        )
    except (KeyError, TypeError, ValueError, ValidationError) as exc:
        raise InvalidQueueEvent("event fields are invalid") from exc


async def process_communication_event(event: CommunicationEvent, temporal_client: Client) -> bool:
    """Start the durable processing workflow and consume the event exactly once.

    Returns ``True`` for a newly processed event and ``False`` for a safe
    duplicate. Database RLS is active before either tenant-owned row is read.
    """
    supported_event_types = {
        "communication.received",
        "work_item.created",
        "work_item.status_changed",
        "approval.requested",
        "approval.decided",
    }
    if event.event_type not in supported_event_types:
        raise InvalidQueueEvent("unsupported event type")

    set_tenant(str(event.organization_id))
    started_workflow_id: str | None = None
    started_work_item_id: UUID | None = None
    started_work_item_status: str | None = None
    started_workflow_type: str | None = None
    try:
        async for session in get_session():
            outbox_event = await session.scalar(
                select(OutboxEvent)
                .where(
                    OutboxEvent.organization_id == event.organization_id,
                    OutboxEvent.id == event.event_id,
                )
                .with_for_update()
            )
            if outbox_event is None:
                raise InvalidQueueEvent("event has no visible durable outbox record")
            if outbox_event.event_type != event.event_type or outbox_event.payload != event.payload:
                raise InvalidQueueEvent("queue event does not match durable outbox record")
            if outbox_event.status == "consumed":
                return False
            if outbox_event.status not in {"pending", "published"}:
                raise InvalidQueueEvent("outbox event is in an invalid state")

            if event.event_type == "communication.received":
                communication = await session.scalar(
                    select(Communication).where(
                        Communication.organization_id == event.organization_id,
                        Communication.id == outbox_event.communication_id,
                    )
                )
                if communication is None:
                    raise InvalidQueueEvent("outbox communication is unavailable")
                if event.payload.get("communication_id") != str(communication.id):
                    raise InvalidQueueEvent("event communication does not match durable record")

                if communication.processing_status == "pending":
                    communication.processing_status = "queued"
                elif communication.processing_status not in {"queued", "preprocessed"}:
                    raise InvalidQueueEvent("communication is in an invalid processing state")
                await session.commit()

                workflow_input = CommunicationWorkflowInput(
                    organization_id=str(event.organization_id),
                    communication_id=str(communication.id),
                    pipeline_version="v1",
                )
                workflow_id = workflow_id_for_communication(workflow_input)
                try:
                    await temporal_client.start_workflow(
                        ProcessCommunicationWorkflow.run,
                        workflow_input,
                        id=workflow_id,
                        task_queue=COMMUNICATION_TASK_QUEUE,
                    )
                except WorkflowAlreadyStartedError:
                    # Stable workflow ID makes queue redelivery idempotent.
                    pass
            elif event.event_type.startswith("work_item."):
                raw_work_item_id = event.payload.get("work_item_id")
                try:
                    work_item_id = UUID(raw_work_item_id)
                except (TypeError, ValueError) as exc:
                    raise InvalidQueueEvent("event work item identifier is invalid") from exc
                work_item = await session.scalar(
                    select(WorkItem).where(
                        WorkItem.organization_id == event.organization_id,
                        WorkItem.id == work_item_id,
                    )
                )
                if work_item is None:
                    raise InvalidQueueEvent("event work item is unavailable")
                if event.payload.get("communication_id") != str(work_item.origin_communication_id):
                    raise InvalidQueueEvent("event origin communication does not match work item")
                item_workflow_input = WorkItemLifecycleInput(
                    organization_id=str(event.organization_id),
                    work_item_id=str(work_item.id),
                    status=work_item.status,
                    row_version=work_item.row_version,
                )
                workflow_id = workflow_id_for_work_item(item_workflow_input)
                status = event.payload.get("status")
                row_version = event.payload.get("row_version")
                valid_statuses = {
                    "NEW",
                    "OPEN",
                    "IN_PROGRESS",
                    "WAITING_CUSTOMER",
                    "WAITING_INTERNAL",
                    "RESOLVED",
                    "CLOSED",
                    "REOPENED",
                    "CANCELLED",
                    "DUPLICATE",
                    "NEEDS_REVIEW",
                }
                if (
                    status not in valid_statuses
                    or type(row_version) is not int
                    or row_version < 1
                    or row_version > work_item.row_version
                ):
                    raise InvalidQueueEvent("work item lifecycle event is invalid")
                try:
                    await temporal_client.start_workflow(
                        WorkItemLifecycleWorkflow.run,
                        item_workflow_input,
                        id=workflow_id,
                        task_queue=WORK_ITEM_TASK_QUEUE,
                    )
                except WorkflowAlreadyStartedError:
                    if event.event_type == "work_item.status_changed":
                        handle = temporal_client.get_workflow_handle(workflow_id)
                        await handle.signal(
                            WorkItemLifecycleWorkflow.status_changed,
                            WorkItemStatusSignal(status=status, row_version=row_version),
                        )
                started_workflow_id = workflow_id
                started_work_item_id = work_item.id
                started_work_item_status = work_item.status
                started_workflow_type = "WorkItemLifecycleWorkflow"
            else:
                raw_approval_id = event.payload.get("approval_id")
                try:
                    approval_id = UUID(raw_approval_id)
                except (TypeError, ValueError) as exc:
                    raise InvalidQueueEvent("event approval identifier is invalid") from exc
                approval = await session.scalar(
                    select(Approval).where(
                        Approval.organization_id == event.organization_id,
                        Approval.id == approval_id,
                    )
                )
                if approval is None:
                    raise InvalidQueueEvent("event approval is unavailable")
                work_item = await session.scalar(
                    select(WorkItem).where(
                        WorkItem.organization_id == event.organization_id,
                        WorkItem.id == approval.work_item_id,
                    )
                )
                if work_item is None or event.payload.get("work_item_id") != str(work_item.id):
                    raise InvalidQueueEvent("event approval work item is unavailable")
                if event.payload.get("communication_id") != str(work_item.origin_communication_id):
                    raise InvalidQueueEvent("event approval communication does not match work item")
                action_version = event.payload.get("action_version")
                status = event.payload.get("status")
                if type(action_version) is not int or action_version != approval.action_version:
                    raise InvalidQueueEvent("event approval version does not match durable record")
                if status != approval.status:
                    raise InvalidQueueEvent("event approval status does not match durable record")
                approval_input = ApprovalWorkflowInput(
                    organization_id=str(event.organization_id),
                    approval_id=str(approval.id),
                    work_item_id=str(work_item.id),
                    action_version=approval.action_version,
                    status=approval.status,
                )
                workflow_id = workflow_id_for_approval(approval_input)
                try:
                    await temporal_client.start_workflow(
                        ApprovalWorkflow.run,
                        approval_input,
                        id=workflow_id,
                        task_queue=APPROVAL_TASK_QUEUE,
                    )
                except WorkflowAlreadyStartedError:
                    if event.event_type == "approval.decided":
                        handle = temporal_client.get_workflow_handle(workflow_id)
                        await handle.signal(
                            ApprovalWorkflow.decision,
                            ApprovalDecisionSignal(
                                action_version=approval.action_version,
                                status=approval.status,
                            ),
                        )
                started_workflow_id = workflow_id
                started_work_item_id = work_item.id
                started_work_item_status = approval.status
                started_workflow_type = "ApprovalWorkflow"

        # The workflow start is durable before the Redis message is acknowledged.
        # Reopen a tenant-scoped transaction to mark the outbox row consumed.
        set_tenant(str(event.organization_id))
        async for session in get_session():
            outbox_event = await session.scalar(
                select(OutboxEvent)
                .where(
                    OutboxEvent.organization_id == event.organization_id,
                    OutboxEvent.id == event.event_id,
                )
                .with_for_update()
            )
            if outbox_event is None:
                raise InvalidQueueEvent("event has no visible durable outbox record")
            if outbox_event.status == "consumed":
                return False
            if outbox_event.status not in {"pending", "published"}:
                raise InvalidQueueEvent("outbox event is in an invalid state")
            if started_workflow_id and started_work_item_id and started_workflow_type:
                execution = await session.scalar(
                    select(WorkflowExecution).where(
                        WorkflowExecution.organization_id == event.organization_id,
                        WorkflowExecution.temporal_workflow_id == started_workflow_id,
                    )
                )
                final = (
                    started_work_item_status in {"CLOSED", "CANCELLED", "DUPLICATE"}
                    if started_workflow_type == "WorkItemLifecycleWorkflow"
                    else started_work_item_status
                    in {"approved", "rejected", "expired", "cancelled"}
                )
                if execution is None:
                    execution = WorkflowExecution(
                        organization_id=event.organization_id,
                        work_item_id=started_work_item_id,
                        temporal_workflow_id=started_workflow_id,
                        workflow_type=started_workflow_type,
                        status="completed" if final else "running",
                        started_at=utc_now(),
                        completed_at=utc_now() if final else None,
                    )
                    session.add(execution)
                elif final:
                    execution.status = "completed"
                    execution.completed_at = utc_now()
            outbox_event.status = "consumed"
            await session.commit()
            return True
    finally:
        clear_tenant()
    raise RuntimeError("database session did not yield")
