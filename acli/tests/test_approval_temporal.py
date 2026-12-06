"""Approval workflow waits for the matching version's human decision."""

import asyncio
import os
from contextlib import suppress
from uuid import uuid4

import pytest
from temporalio.client import Client
from temporalio.worker import Worker

from acli.workflows.approval import (
    APPROVAL_TASK_QUEUE,
    ApprovalWorkflow,
    workflow_id_for_approval,
)
from acli.workflows.schemas import ApprovalDecisionSignal, ApprovalWorkflowInput


@pytest.mark.skipif(
    not os.getenv("ACLI_TEST_TEMPORAL_ADDRESS"),
    reason="requires local Temporal service",
)
def test_approval_workflow_ignores_wrong_action_version():
    address = os.environ["ACLI_TEST_TEMPORAL_ADDRESS"]
    approval_input = ApprovalWorkflowInput(
        organization_id=str(uuid4()),
        approval_id=str(uuid4()),
        work_item_id=str(uuid4()),
        action_version=7,
        status="pending",
    )

    async def run():
        client = await Client.connect(target_host=address, namespace="default")
        worker = Worker(client, task_queue=APPROVAL_TASK_QUEUE, workflows=[ApprovalWorkflow])
        worker_task = asyncio.create_task(worker.run())
        try:
            handle = await client.start_workflow(
                ApprovalWorkflow.run,
                approval_input,
                id=workflow_id_for_approval(approval_input),
                task_queue=APPROVAL_TASK_QUEUE,
            )
            await handle.signal(
                ApprovalWorkflow.decision,
                ApprovalDecisionSignal(action_version=6, status="approved"),
            )
            await handle.signal(
                ApprovalWorkflow.decision,
                ApprovalDecisionSignal(action_version=7, status="rejected"),
            )
            assert await asyncio.wait_for(handle.result(), timeout=30) == "rejected"
        finally:
            worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task

    asyncio.run(run())
