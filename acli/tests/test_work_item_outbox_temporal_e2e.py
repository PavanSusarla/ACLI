"""Redis delivery starts and signals tenant-scoped work-item workflows."""

import asyncio
import json
import os
import uuid
from contextlib import suppress

import psycopg2
import pytest
from redis.asyncio import Redis
from temporalio.client import Client
from temporalio.worker import Worker

from acli.event_queue.redis_consumer import RedisStreamConsumer
from acli.workflows.approval import (
    APPROVAL_TASK_QUEUE,
    ApprovalWorkflow,
    workflow_id_for_approval,
)
from acli.workflows.schemas import ApprovalWorkflowInput, WorkItemLifecycleInput
from acli.workflows.work_item import (
    WORK_ITEM_TASK_QUEUE,
    WorkItemLifecycleWorkflow,
    workflow_id_for_work_item,
)

pytestmark = pytest.mark.skipif(
    not all(
        os.getenv(name)
        for name in ("ACLI_TEST_DATABASE_URL", "ACLI_TEST_REDIS_URL", "ACLI_TEST_TEMPORAL_ADDRESS")
    ),
    reason="requires PostgreSQL, Redis, and Temporal",
)


def test_work_item_outbox_event_starts_and_signals_temporal_lifecycle():
    database_url = os.environ["ACLI_TEST_DATABASE_URL"]
    redis_url = os.environ["ACLI_TEST_REDIS_URL"]
    temporal_address = os.environ["ACLI_TEST_TEMPORAL_ADDRESS"]
    organization_id, communication_id, work_item_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    created_event_id, status_event_id = uuid.uuid4(), uuid.uuid4()
    approval_id, approval_requested_event_id, approval_decided_event_id = (
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
    )
    identity_id, membership_id = uuid.uuid4(), uuid.uuid4()
    key = uuid.uuid4().hex * 2
    stream_name = f"acli:test:work-item:{work_item_id}:events"
    group_name = f"acli:test:work-item:{work_item_id}:group"
    dead_letter_stream = f"acli:test:work-item:{work_item_id}:dead-letter"

    connection = psycopg2.connect(database_url)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
            )
            cursor.execute(
                "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                (
                    str(organization_id),
                    "Lifecycle Test",
                    f"life-{organization_id}",
                ),
            )
            cursor.execute(
                "INSERT INTO identities (id, issuer, subject) VALUES (%s, %s, %s)",
                (str(identity_id), "https://approval-test.example", str(identity_id)),
            )
            cursor.execute(
                "INSERT INTO organization_memberships (id, organization_id, identity_id) VALUES (%s, %s, %s)",
                (str(membership_id), str(organization_id), str(identity_id)),
            )
            cursor.execute(
                """INSERT INTO communications
                   (id, organization_id, channel, message_text, raw_payload)
                   VALUES (%s, %s, 'web_form', 'lifecycle request', '{}'::json)""",
                (str(communication_id), str(organization_id)),
            )
            cursor.execute(
                """INSERT INTO work_items
                   (id, organization_id, item_type, status, intent_code, intent_position,
                    origin_communication_id, idempotency_key)
                   VALUES (%s, %s, 'GENERAL_REQUEST', 'NEW', 'GENERAL_ENQUIRY', 0, %s, %s)""",
                (str(work_item_id), str(organization_id), str(communication_id), key),
            )
            cursor.execute(
                """INSERT INTO outbox_events
                   (id, organization_id, communication_id, event_type, payload, status)
                   VALUES (%s, %s, %s, 'work_item.created', %s::json, 'published')""",
                (
                    str(created_event_id),
                    str(organization_id),
                    str(communication_id),
                    json.dumps(
                        {
                            "work_item_id": str(work_item_id),
                            "communication_id": str(communication_id),
                            "status": "NEW",
                            "row_version": 1,
                        }
                    ),
                ),
            )
            cursor.execute(
                """INSERT INTO approvals
                   (id, organization_id, work_item_id, action_version, action_type,
                    action_payload, requested_by_membership_id, status)
                   VALUES (%s, %s, %s, 1, 'proposal', '{\"summary\":\"review\"}'::json, %s, 'pending')""",
                (str(approval_id), str(organization_id), str(work_item_id), str(membership_id)),
            )
            cursor.execute(
                """INSERT INTO outbox_events
                   (id, organization_id, communication_id, event_type, payload, status)
                   VALUES (%s, %s, %s, 'approval.requested', %s::json, 'published')""",
                (
                    str(approval_requested_event_id),
                    str(organization_id),
                    str(communication_id),
                    json.dumps(
                        {
                            "approval_id": str(approval_id),
                            "work_item_id": str(work_item_id),
                            "communication_id": str(communication_id),
                            "action_version": 1,
                            "status": "pending",
                        }
                    ),
                ),
            )
        connection.commit()
    finally:
        connection.close()

    async def run_delivery():
        from acli.db.session import create_engine_and_factory, dispose_engine

        await dispose_engine()
        create_engine_and_factory(database_url.replace("postgresql://", "postgresql+asyncpg://", 1))
        redis = Redis.from_url(redis_url, decode_responses=True)
        client = await Client.connect(target_host=temporal_address, namespace="default")
        consumer = RedisStreamConsumer(
            redis_url,
            client,
            stream_name=stream_name,
            group_name=group_name,
            dead_letter_stream=dead_letter_stream,
        )
        worker = Worker(
            client, task_queue=WORK_ITEM_TASK_QUEUE, workflows=[WorkItemLifecycleWorkflow]
        )
        approval_worker = Worker(
            client, task_queue=APPROVAL_TASK_QUEUE, workflows=[ApprovalWorkflow]
        )
        worker_task = asyncio.create_task(worker.run())
        approval_worker_task = asyncio.create_task(approval_worker.run())
        try:
            await consumer.ensure_group()
            created_payload = {
                "work_item_id": str(work_item_id),
                "communication_id": str(communication_id),
                "status": "NEW",
                "row_version": 1,
            }
            created_message = await redis.xadd(
                stream_name,
                {
                    "event_id": str(created_event_id),
                    "organization_id": str(organization_id),
                    "event_type": "work_item.created",
                    "payload": json.dumps(created_payload, separators=(",", ":")),
                },
            )
            await consumer._handle(
                created_message,
                {
                    "event_id": str(created_event_id),
                    "organization_id": str(organization_id),
                    "event_type": "work_item.created",
                    "payload": json.dumps(created_payload, separators=(",", ":")),
                },
            )

            connection = psycopg2.connect(database_url)
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
                    )
                    cursor.execute(
                        "UPDATE work_items SET status='CLOSED', row_version=2 WHERE organization_id=%s AND id=%s",
                        (str(organization_id), str(work_item_id)),
                    )
                    cursor.execute(
                        """INSERT INTO outbox_events
                           (id, organization_id, communication_id, event_type, payload, status)
                           VALUES (%s, %s, %s, 'work_item.status_changed', %s::json, 'published')""",
                        (
                            str(status_event_id),
                            str(organization_id),
                            str(communication_id),
                            json.dumps(
                                {
                                    "work_item_id": str(work_item_id),
                                    "communication_id": str(communication_id),
                                    "status": "CLOSED",
                                    "row_version": 2,
                                }
                            ),
                        ),
                    )
                connection.commit()
            finally:
                connection.close()

            status_payload = {
                "work_item_id": str(work_item_id),
                "communication_id": str(communication_id),
                "status": "CLOSED",
                "row_version": 2,
            }
            status_message = await redis.xadd(
                stream_name,
                {
                    "event_id": str(status_event_id),
                    "organization_id": str(organization_id),
                    "event_type": "work_item.status_changed",
                    "payload": json.dumps(status_payload, separators=(",", ":")),
                },
            )
            await consumer._handle(
                status_message,
                {
                    "event_id": str(status_event_id),
                    "organization_id": str(organization_id),
                    "event_type": "work_item.status_changed",
                    "payload": json.dumps(status_payload, separators=(",", ":")),
                },
            )
            lifecycle_input = WorkItemLifecycleInput(
                organization_id=str(organization_id),
                work_item_id=str(work_item_id),
                status="NEW",
                row_version=1,
            )
            handle = client.get_workflow_handle(workflow_id_for_work_item(lifecycle_input))
            assert await asyncio.wait_for(handle.result(), timeout=30) == "CLOSED"

            approval_payload = {
                "approval_id": str(approval_id),
                "work_item_id": str(work_item_id),
                "communication_id": str(communication_id),
                "action_version": 1,
                "status": "pending",
            }
            approval_message = await redis.xadd(
                stream_name,
                {
                    "event_id": str(approval_requested_event_id),
                    "organization_id": str(organization_id),
                    "event_type": "approval.requested",
                    "payload": json.dumps(approval_payload, separators=(",", ":")),
                },
            )
            await consumer._handle(
                approval_message,
                {
                    "event_id": str(approval_requested_event_id),
                    "organization_id": str(organization_id),
                    "event_type": "approval.requested",
                    "payload": json.dumps(approval_payload, separators=(",", ":")),
                },
            )

            connection = psycopg2.connect(database_url)
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
                    )
                    cursor.execute(
                        "UPDATE approvals SET status='approved', decided_by_membership_id=%s, decided_at=now() WHERE organization_id=%s AND id=%s",
                        (str(membership_id), str(organization_id), str(approval_id)),
                    )
                    cursor.execute(
                        """INSERT INTO outbox_events
                           (id, organization_id, communication_id, event_type, payload, status)
                           VALUES (%s, %s, %s, 'approval.decided', %s::json, 'published')""",
                        (
                            str(approval_decided_event_id),
                            str(organization_id),
                            str(communication_id),
                            json.dumps(
                                {
                                    "approval_id": str(approval_id),
                                    "work_item_id": str(work_item_id),
                                    "communication_id": str(communication_id),
                                    "action_version": 1,
                                    "status": "approved",
                                }
                            ),
                        ),
                    )
                connection.commit()
            finally:
                connection.close()

            decided_payload = {**approval_payload, "status": "approved"}
            decided_message = await redis.xadd(
                stream_name,
                {
                    "event_id": str(approval_decided_event_id),
                    "organization_id": str(organization_id),
                    "event_type": "approval.decided",
                    "payload": json.dumps(decided_payload, separators=(",", ":")),
                },
            )
            await consumer._handle(
                decided_message,
                {
                    "event_id": str(approval_decided_event_id),
                    "organization_id": str(organization_id),
                    "event_type": "approval.decided",
                    "payload": json.dumps(decided_payload, separators=(",", ":")),
                },
            )
            approval_input = ApprovalWorkflowInput(
                organization_id=str(organization_id),
                approval_id=str(approval_id),
                work_item_id=str(work_item_id),
                action_version=1,
                status="pending",
            )
            approval_handle = client.get_workflow_handle(workflow_id_for_approval(approval_input))
            assert await asyncio.wait_for(approval_handle.result(), timeout=30) == "approved"
            pending = await redis.xpending_range(
                stream_name, group_name, min="-", max="+", count=10
            )
            assert pending == []
        finally:
            await redis.delete(stream_name, dead_letter_stream)
            await consumer.close()
            await redis.aclose()
            worker_task.cancel()
            approval_worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task
            with suppress(asyncio.CancelledError):
                await approval_worker_task
            await dispose_engine()

    try:
        asyncio.run(run_delivery())
        connection = psycopg2.connect(database_url)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
                )
                cursor.execute(
                    "SELECT status FROM outbox_events WHERE id IN (%s, %s, %s, %s) ORDER BY id",
                    (
                        str(created_event_id),
                        str(status_event_id),
                        str(approval_requested_event_id),
                        str(approval_decided_event_id),
                    ),
                )
                assert [row[0] for row in cursor.fetchall()] == ["consumed"] * 4
                cursor.execute(
                    "SELECT workflow_type, status FROM workflow_executions WHERE organization_id=%s AND work_item_id=%s ORDER BY workflow_type",
                    (str(organization_id), str(work_item_id)),
                )
                assert cursor.fetchall() == [
                    ("ApprovalWorkflow", "completed"),
                    ("WorkItemLifecycleWorkflow", "completed"),
                ]
        finally:
            connection.close()
    finally:
        cleanup = psycopg2.connect(database_url)
        try:
            with cleanup.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
                )
                cursor.execute("DELETE FROM organizations WHERE id=%s", (str(organization_id),))
            cleanup.commit()
        finally:
            cleanup.close()
