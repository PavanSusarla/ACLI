"""End-to-end Temporal preprocessing workflow test."""

import asyncio
import os
import uuid
from contextlib import suppress

import psycopg2
import pytest
from temporalio.client import Client
from temporalio.worker import Worker

from acli.workflows.activities import analyze_communication_activity, preprocess_communication
from acli.workflows.communication import (
    COMMUNICATION_TASK_QUEUE,
    ProcessCommunicationWorkflow,
    workflow_id_for_communication,
)
from acli.workflows.schemas import CommunicationWorkflowInput, PreprocessResult

pytestmark = pytest.mark.skipif(
    not os.getenv("ACLI_TEST_DATABASE_URL") or not os.getenv("ACLI_TEST_TEMPORAL_ADDRESS"),
    reason="requires PostgreSQL and a local Temporal service",
)


def test_temporal_workflow_preprocesses_tenant_communication():
    database_url = os.environ["ACLI_TEST_DATABASE_URL"]
    temporal_address = os.environ["ACLI_TEST_TEMPORAL_ADDRESS"]
    organization_id, communication_id = uuid.uuid4(), uuid.uuid4()
    slug = f"temporal-{organization_id}"

    connection = psycopg2.connect(database_url)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
            )
            cursor.execute(
                "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                (str(organization_id), "Temporal Test", slug),
            )
            cursor.execute(
                "INSERT INTO communications (id, organization_id, channel, message_text, raw_payload, processing_status) VALUES (%s, %s, 'web_form', %s, '{}'::json, 'queued')",
                (str(communication_id), str(organization_id), "  Hello\r\n\r\n  ACLI  "),
            )
        connection.commit()
    finally:
        connection.close()

    workflow_input = CommunicationWorkflowInput(
        organization_id=str(organization_id),
        communication_id=str(communication_id),
        pipeline_version="test-v1",
    )

    async def run_workflow():
        from acli.db.session import create_engine_and_factory, dispose_engine

        client = await Client.connect(target_host=temporal_address, namespace="default")
        await dispose_engine()
        test_database_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        create_engine_and_factory(test_database_url)
        test_task_queue = f"{COMMUNICATION_TASK_QUEUE}-test-{communication_id}"
        worker = Worker(
            client,
            task_queue=test_task_queue,
            workflows=[ProcessCommunicationWorkflow],
            activities=[preprocess_communication, analyze_communication_activity],
        )
        worker_task = asyncio.create_task(worker.run())
        try:
            handle = await client.start_workflow(
                ProcessCommunicationWorkflow.run,
                workflow_input,
                id=workflow_id_for_communication(workflow_input),
                task_queue=test_task_queue,
            )
            result = await handle.result()
            if isinstance(result, dict):
                result = PreprocessResult(**result)
            assert result.status == "preprocessed"
            assert result.normalized_characters == len("Hello\n\n  ACLI")
            assert result.intelligence_status == "review_required"
            assert "inference_disabled" in result.review_reasons
        finally:
            worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task
            await dispose_engine()

    try:
        asyncio.run(run_workflow())
        connection = psycopg2.connect(database_url)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
                )
                cursor.execute(
                    "SELECT processing_status, normalized FROM communications WHERE id = %s",
                    (str(communication_id),),
                )
                assert cursor.fetchone() == ("review_required", "Hello\n\n  ACLI")
        finally:
            connection.close()
    finally:
        connection = psycopg2.connect(database_url)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
                )
                cursor.execute("DELETE FROM organizations WHERE id = %s", (str(organization_id),))
            connection.commit()
        finally:
            connection.close()
