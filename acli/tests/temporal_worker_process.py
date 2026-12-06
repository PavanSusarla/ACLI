"""Standalone Temporal worker process for the process-loss integration test."""

import asyncio
import os
import sys
from pathlib import Path
from uuid import UUID

from temporalio.client import Client
from temporalio.worker import Worker

import acli.workflows.activities as activities
from acli.db.session import create_engine_and_factory
from tests.temporal_crash_workflow import CrashRecoveryAcceptanceWorkflow
from tests.test_intelligence_graph import FixtureProvider


class BlockingProvider(FixtureProvider):
    def __init__(self, communication_id: UUID, entered_marker: Path):
        super().__init__(communication_id)
        self.entered_marker = entered_marker

    async def invoke(self, *, task, output_schema, source_text, trusted_context):
        if task.startswith("specialist:") and not getattr(self, "blocked_once", False):
            self.blocked_once = True
            self.entered_marker.write_text("specialist call started", encoding="utf-8")
            await asyncio.sleep(60)
        return await super().invoke(
            task=task,
            output_schema=output_schema,
            source_text=source_text,
            trusted_context=trusted_context,
        )


async def main() -> None:
    task_queue, organization_id, communication_id, mode = sys.argv[1:5]
    provider = (
        BlockingProvider(UUID(communication_id), Path(sys.argv[5]))
        if mode == "blocking"
        else FixtureProvider(UUID(communication_id))
    )
    activities.get_configured_structured_provider = lambda: provider
    create_engine_and_factory(os.environ["DATABASE_URL"])
    temporal = await Client.connect(
        target_host=os.environ["ACLI_TEST_TEMPORAL_ADDRESS"], namespace="default"
    )
    worker = Worker(
        temporal,
        task_queue=task_queue,
        workflows=[CrashRecoveryAcceptanceWorkflow],
        activities=[activities.preprocess_communication, activities.analyze_communication_activity],
    )
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
