"""Website form ingestion tests against the restricted PostgreSQL role."""

import hashlib
import json
import os
import secrets
import uuid

import psycopg2
import pytest
from fastapi.testclient import TestClient

from apps.api.main import app

pytestmark = pytest.mark.skipif(
    not os.getenv("ACLI_TEST_DATABASE_URL"),
    reason="requires a dedicated migrated PostgreSQL test database",
)


def test_ingestion_is_tenant_scoped_idempotent_and_revocable(monkeypatch):
    """Accepted writes preserve input and outbox atomically; retries are safe."""
    from apps.api.routers import communications

    async def no_rate_limit(**_kwargs):
        return None

    monkeypatch.setattr(communications, "check_ingestion_rate_limit", no_rate_limit)
    database_url = os.environ["ACLI_TEST_DATABASE_URL"]
    organization_id, key_id = uuid.uuid4(), uuid.uuid4()
    credential_secret = secrets.token_urlsafe(32)
    credential = f"{organization_id}.{key_id}.{credential_secret}"
    key_hash = hashlib.sha256(credential_secret.encode()).hexdigest()
    slug = f"ingestion-{organization_id}"

    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
            )
            cursor.execute(
                "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                (str(organization_id), "Ingestion Test", slug),
            )
            cursor.execute(
                "INSERT INTO ingestion_keys (id, organization_id, key_hash, label) VALUES (%s, %s, %s, 'test key')",
                (str(key_id), str(organization_id), key_hash),
            )
        conn.commit()
    finally:
        conn.close()

    payload = {
        "name": "  Jordan Example  ",
        "email": "jordan@example.com",
        "company": "Example Co",
        "message": "Need help with onboarding.",
        "consent": True,
    }
    raw_body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    headers = {"X-ACLI-Ingestion-Key": credential, "Idempotency-Key": "form-submission-1"}
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/communications",
                headers={**headers, "Content-Type": "application/json"},
                content=raw_body,
            )
            assert created.status_code == 202, created.text
            response = created.json()
            assert response["accepted"] is True
            assert response["duplicate"] is False

            duplicate = client.post(
                "/api/v1/communications",
                headers={**headers, "Content-Type": "application/json"},
                content=raw_body,
            )
            assert duplicate.status_code == 202
            assert duplicate.json() == {**response, "duplicate": True}

            conflict = client.post(
                "/api/v1/communications",
                headers=headers,
                json={**payload, "message": "Changed payload"},
            )
            assert conflict.status_code == 409

            forged_tenant = client.post(
                "/api/v1/communications",
                headers={
                    **headers,
                    "X-ACLI-Ingestion-Key": f"{uuid.uuid4()}.{key_id}.{credential_secret}",
                    "Idempotency-Key": "form-submission-forged",
                },
                json=payload,
            )
            assert forged_tenant.status_code == 401

            conn = psycopg2.connect(database_url)
            try:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
                    )
                    cursor.execute(
                        "SELECT raw_payload, raw_payload_bytes, sender_name, message_text FROM communications WHERE id = %s",
                        (response["communication_id"],),
                    )
                    stored_payload, stored_raw_body, sender_name, message_text = cursor.fetchone()
                    assert stored_payload == payload
                    assert bytes(stored_raw_body) == raw_body
                    assert sender_name == "Jordan Example"
                    assert message_text == payload["message"]
                    cursor.execute(
                        "SELECT id, event_type, payload FROM outbox_events WHERE communication_id = %s",
                        (response["communication_id"],),
                    )
                    outbox_id, event_type, event_payload = cursor.fetchone()
                    assert outbox_id is not None
                conn.commit()
            finally:
                conn.close()

            from acli.outbox.consumer import (
                parse_communication_event,
                process_communication_event,
            )
            from acli.workflows.activities import preprocess_communication
            from acli.workflows.communication import workflow_id_for_communication
            from acli.workflows.schemas import CommunicationWorkflowInput

            class FakeTemporalClient:
                def __init__(self):
                    self.workflow_ids = []

                async def start_workflow(self, _workflow, _input, *, id, task_queue):
                    self.workflow_ids.append((id, task_queue))

            class UnavailableTemporalClient:
                async def start_workflow(self, *_args, **_kwargs):
                    raise ConnectionError("Temporal unavailable")

            queued_event = parse_communication_event(
                {
                    "event_id": str(outbox_id),
                    "organization_id": str(organization_id),
                    "event_type": event_type,
                    "payload": json.dumps(event_payload),
                }
            )
            with pytest.raises(ConnectionError):
                client.portal.call(
                    process_communication_event,
                    queued_event,
                    UnavailableTemporalClient(),
                )
            temporal_client = FakeTemporalClient()
            assert (
                client.portal.call(process_communication_event, queued_event, temporal_client)
                is True
            )
            assert (
                client.portal.call(process_communication_event, queued_event, temporal_client)
                is False
            )
            workflow_input = CommunicationWorkflowInput(
                organization_id=str(organization_id),
                communication_id=response["communication_id"],
                pipeline_version="v1",
            )
            assert temporal_client.workflow_ids == [
                (workflow_id_for_communication(workflow_input), "acli-communication-processing")
            ]
            activity_result = client.portal.call(preprocess_communication, workflow_input)
            assert activity_result.status == "preprocessed"

            conn = psycopg2.connect(database_url)
            try:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
                    )
                    cursor.execute(
                        "SELECT processing_status, normalized FROM communications WHERE id = %s",
                        (response["communication_id"],),
                    )
                    processing_status, normalized = cursor.fetchone()
                    assert processing_status == "preprocessed"
                    assert normalized == payload["message"]
                    cursor.execute(
                        "SELECT status FROM outbox_events WHERE id = %s", (str(outbox_id),)
                    )
                    assert cursor.fetchone()[0] == "consumed"
                    cursor.execute(
                        "UPDATE ingestion_keys SET status = 'revoked' WHERE id = %s", (str(key_id),)
                    )
                conn.commit()
            finally:
                conn.close()

            revoked = client.post(
                "/api/v1/communications",
                headers={**headers, "Idempotency-Key": "form-submission-2"},
                json=payload,
            )
            assert revoked.status_code == 401
            # TestClient closes its event loop on exit; dispose the async pool
            # while still on that loop so later integration tests get a fresh one.
            from acli.db.session import dispose_engine

            client.portal.call(dispose_engine)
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


def test_website_form_schema_rejects_unknown_fields():
    from pydantic import ValidationError

    from apps.api.routers.communications import CommunicationCreate

    with pytest.raises(ValidationError):
        CommunicationCreate.model_validate(
            {
                "name": "Jordan",
                "email": "jordan@example.com",
                "message": "Hello",
                "consent": True,
                "organization_id": str(uuid.uuid4()),
            }
        )
