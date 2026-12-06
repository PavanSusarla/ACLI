"""Temporal lifecycle signals are durable and reject stale row versions."""

import asyncio
import os
from contextlib import suppress
from uuid import uuid4

import pytest
from temporalio.client import Client
from temporalio.worker import Worker

from acli.workflows.schemas import WorkItemLifecycleInput, WorkItemStatusSignal
from acli.workflows.work_item import (
    WORK_ITEM_TASK_QUEUE,
    WorkItemLifecycleWorkflow,
    workflow_id_for_work_item,
)


@pytest.mark.skipif(
    not os.getenv("ACLI_TEST_TEMPORAL_ADDRESS"),
    reason="requires local Temporal service",
)
def test_work_item_lifecycle_ignores_stale_signal_and_completes_closed():
    address = os.environ["ACLI_TEST_TEMPORAL_ADDRESS"]
    workflow_input = WorkItemLifecycleInput(
        organization_id=str(uuid4()),
        work_item_id=str(uuid4()),
        status="NEW",
        row_version=1,
    )

    async def run():
        client = await Client.connect(target_host=address, namespace="default")
        worker = Worker(
            client,
            task_queue=WORK_ITEM_TASK_QUEUE,
            workflows=[WorkItemLifecycleWorkflow],
        )
        worker_task = asyncio.create_task(worker.run())
        try:
            handle = await client.start_workflow(
                WorkItemLifecycleWorkflow.run,
                workflow_input,
                id=workflow_id_for_work_item(workflow_input),
                task_queue=WORK_ITEM_TASK_QUEUE,
            )
            await handle.signal(
                WorkItemLifecycleWorkflow.status_changed,
                WorkItemStatusSignal(status="OPEN", row_version=2),
            )
            await handle.signal(
                WorkItemLifecycleWorkflow.status_changed,
                WorkItemStatusSignal(status="NEW", row_version=1),
            )
            await handle.signal(
                WorkItemLifecycleWorkflow.status_changed,
                WorkItemStatusSignal(status="CLOSED", row_version=3),
            )
            assert await asyncio.wait_for(handle.result(), timeout=30) == "CLOSED"
        finally:
            worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task

    asyncio.run(run())
