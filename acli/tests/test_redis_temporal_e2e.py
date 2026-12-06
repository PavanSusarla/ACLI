"""Exercise Redis Streams delivery through tenant validation into Temporal."""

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

import acli.outbox.consumer as outbox_consumer
from acli.event_queue.redis_consumer import (
    RedisStreamConsumer,
)
from acli.workflows.activities import analyze_communication_activity, preprocess_communication
from acli.workflows.communication import (
    COMMUNICATION_TASK_QUEUE,
    ProcessCommunicationWorkflow,
    workflow_id_for_communication,
)
from acli.workflows.schemas import CommunicationWorkflowInput, PreprocessResult

pytestmark = pytest.mark.skipif(
    not all(
        os.getenv(name)
        for name in (
            "ACLI_TEST_DATABASE_URL",
            "ACLI_TEST_REDIS_URL",
            "ACLI_TEST_TEMPORAL_ADDRESS",
        )
    ),
    reason="requires PostgreSQL, Redis, and a local Temporal service",
)


def _async_database_url(database_url: str) -> str:
    if database_url.startswith("postgresql+psycopg2://"):
        return database_url.replace("postgresql+psycopg2://", "postgresql+asyncpg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    raise ValueError("ACLI_TEST_DATABASE_URL must use a PostgreSQL URL")


def test_redis_event_is_tenant_validated_started_in_temporal_and_acknowledged(monkeypatch):
    database_url = os.environ["ACLI_TEST_DATABASE_URL"]
    redis_url = os.environ["ACLI_TEST_REDIS_URL"]
    temporal_address = os.environ["ACLI_TEST_TEMPORAL_ADDRESS"]
    organization_id, communication_id, event_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    slug = f"redis-temporal-{organization_id}"
    payload = {"communication_id": str(communication_id)}
    test_task_queue = f"{COMMUNICATION_TASK_QUEUE}-test-{communication_id}"
    monkeypatch.setattr(outbox_consumer, "COMMUNICATION_TASK_QUEUE", test_task_queue)

    connection = psycopg2.connect(database_url)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
            )
            cursor.execute(
                "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                (str(organization_id), "Redis Temporal Test", slug),
            )
            cursor.execute(
                """INSERT INTO communications
                   (id, organization_id, channel, message_text, raw_payload, processing_status)
                   VALUES (%s, %s, 'web_form', %s, '{}'::json, 'queued')""",
                (str(communication_id), str(organization_id), "Redis\r\n  Temporal"),
            )
            cursor.execute(
                """INSERT INTO outbox_events
                   (id, organization_id, communication_id, event_type, payload, status)
                   VALUES (%s, %s, %s, 'communication.received', %s::json, 'published')""",
                (str(event_id), str(organization_id), str(communication_id), json.dumps(payload)),
            )
        connection.commit()
    finally:
        connection.close()

    async def run_delivery() -> None:
        from acli.core.config import get_settings
        from acli.db.session import create_engine_and_factory, dispose_engine

        await dispose_engine()
        get_settings().app_debug = False
        create_engine_and_factory(_async_database_url(database_url))
        redis = Redis.from_url(redis_url, decode_responses=True)
        temporal_client = await Client.connect(target_host=temporal_address, namespace="default")
        stream_name = f"acli:test:{communication_id}:events"
        group_name = f"acli:test:{communication_id}:group"
        dead_letter_stream = f"acli:test:{communication_id}:dead-letter"
        consumer = RedisStreamConsumer(
            redis_url,
            temporal_client,
            stream_name=stream_name,
            group_name=group_name,
            dead_letter_stream=dead_letter_stream,
        )
        worker = Worker(
            temporal_client,
            task_queue=test_task_queue,
            workflows=[ProcessCommunicationWorkflow],
            activities=[preprocess_communication, analyze_communication_activity],
        )
        worker_task = asyncio.create_task(worker.run())
        message_id = None
        try:
            await consumer.ensure_group()
            message_id = await redis.xadd(
                stream_name,
                {
                    "event_id": str(event_id),
                    "organization_id": str(organization_id),
                    "event_type": "communication.received",
                    "payload": json.dumps(payload, separators=(",", ":")),
                },
            )
            response = await redis.xreadgroup(
                group_name,
                consumer._consumer_name,
                {stream_name: ">"},
                count=1,
                block=2_000,
            )
            assert response and response[0][1][0][0] == message_id
            await consumer._handle(message_id, response[0][1][0][1])

            workflow_input = CommunicationWorkflowInput(
                organization_id=str(organization_id),
                communication_id=str(communication_id),
                pipeline_version="v1",
            )
            handle = temporal_client.get_workflow_handle(
                workflow_id_for_communication(workflow_input)
            )
            result = await asyncio.wait_for(handle.result(), timeout=60)
            if isinstance(result, dict):
                result = PreprocessResult(**result)
            assert result.status == "preprocessed"
            assert result.normalized_characters == len("Redis\n  Temporal")
            assert result.intelligence_status == "review_required"
            assert "inference_disabled" in result.review_reasons
            pending = await redis.xpending_range(
                stream_name,
                group_name,
                min=message_id,
                max=message_id,
                count=1,
            )
            assert pending == []
        finally:
            await redis.delete(stream_name, dead_letter_stream)
            await consumer.close()
            await redis.aclose()
            worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task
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
                    "SELECT status FROM outbox_events WHERE id = %s",
                    (str(event_id),),
                )
                assert cursor.fetchone() == ("consumed",)
                cursor.execute(
                    "SELECT processing_status, normalized FROM communications WHERE id = %s",
                    (str(communication_id),),
                )
                assert cursor.fetchone() == ("review_required", "Redis\n  Temporal")
        finally:
            connection.close()
    finally:
        cleanup = psycopg2.connect(database_url)
        try:
            with cleanup.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
                )
                cursor.execute("DELETE FROM organizations WHERE id = %s", (str(organization_id),))
            cleanup.commit()
        finally:
            cleanup.close()
