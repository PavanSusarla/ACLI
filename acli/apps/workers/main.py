"""Tenant-scoped transactional outbox dispatcher process."""

import asyncio
import os
from uuid import UUID

from acli.core.logging import configure_logging, get_logger
from acli.core.tenancy import clear_tenant, set_tenant
from acli.db.session import dispose_engine, get_session
from acli.event_queue.redis_consumer import RedisStreamConsumer
from acli.event_queue.redis_streams import RedisStreamPublisher
from acli.outbox.dispatcher import dispatch_pending_events

logger = get_logger("acli.worker.outbox")


async def run_dispatcher(organization_id: UUID) -> None:
    """Poll and publish outbox rows for one deployment-configured tenant."""
    from acli.core.config import get_settings

    settings = get_settings()
    publisher = RedisStreamPublisher(settings.redis_url)
    try:
        while True:
            set_tenant(str(organization_id))
            published, retried = 0, 0
            try:
                async for session in get_session():
                    published, retried = await dispatch_pending_events(session, publisher)
                if published:
                    logger.info(
                        "outbox_batch_published",
                        organization_id=str(organization_id),
                        count=published,
                    )
            except Exception as exc:
                logger.error(
                    "outbox_dispatch_cycle_failed",
                    organization_id=str(organization_id),
                    error_type=type(exc).__name__,
                )
                retried = 0
            finally:
                clear_tenant()
            await asyncio.sleep(0.25 if published or retried else 2.0)
    finally:
        await publisher.close()


def main() -> None:
    configure_logging()
    raw_organization_id = os.environ.get("ACLI_WORKER_ORGANIZATION_ID", "")
    organization_id: UUID | None = None
    if raw_organization_id:
        try:
            organization_id = UUID(raw_organization_id)
        except ValueError as exc:
            raise SystemExit("ACLI_WORKER_ORGANIZATION_ID must be a valid tenant UUID") from exc
    else:
        logger.warning(
            "outbox_dispatcher_disabled",
            reason="ACLI_WORKER_ORGANIZATION_ID is not configured",
        )
    from temporalio.client import Client
    from temporalio.worker import Worker

    from acli.core.config import get_settings
    from acli.workflows.activities import analyze_communication_activity, preprocess_communication
    from acli.workflows.approval import APPROVAL_TASK_QUEUE, ApprovalWorkflow
    from acli.workflows.communication import (
        COMMUNICATION_TASK_QUEUE,
        ProcessCommunicationWorkflow,
    )
    from acli.workflows.work_item import (
        WORK_ITEM_TASK_QUEUE,
        WorkItemLifecycleWorkflow,
    )

    async def run() -> None:
        settings = get_settings()
        while True:
            try:
                temporal_client = await Client.connect(
                    target_host=f"{settings.temporal_host}:{settings.temporal_port}",
                    namespace=settings.temporal_namespace,
                )
                break
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("temporal_connection_retry", error_type=type(exc).__name__)
                await asyncio.sleep(5)
        consumer = RedisStreamConsumer(
            settings.redis_url,
            temporal_client,
            max_deliveries=settings.redis_stream_max_deliveries,
        )

        async def run_consumer() -> None:
            try:
                await consumer.run()
            finally:
                await consumer.close()

        workflow_worker = Worker(
            temporal_client,
            task_queue=COMMUNICATION_TASK_QUEUE,
            workflows=[ProcessCommunicationWorkflow],
            activities=[preprocess_communication, analyze_communication_activity],
        )
        lifecycle_worker = Worker(
            temporal_client,
            task_queue=WORK_ITEM_TASK_QUEUE,
            workflows=[WorkItemLifecycleWorkflow],
        )
        approval_worker = Worker(
            temporal_client,
            task_queue=APPROVAL_TASK_QUEUE,
            workflows=[ApprovalWorkflow],
        )

        tasks = [
            run_consumer(),
            workflow_worker.run(),
            lifecycle_worker.run(),
            approval_worker.run(),
        ]
        if organization_id is not None:
            tasks.append(run_dispatcher(organization_id))

        try:
            await asyncio.gather(*tasks)
        finally:
            await dispose_engine()

    asyncio.run(run())


if __name__ == "__main__":
    main()
