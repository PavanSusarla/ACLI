"""Persist tenant-grounded intelligence as idempotent work items."""

import asyncio
import base64
import hashlib
import json
import os
import secrets
import sys
import tempfile
import time
import uuid
from types import SimpleNamespace

import psycopg2
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jose import jwt
from temporalio.client import Client

import apps.api.dependencies.auth as auth
from acli.db.session import dispose_engine
from acli.workflows.activities import analyze_communication_activity
from acli.workflows.communication import workflow_id_for_communication
from acli.workflows.schemas import CommunicationWorkflowInput
from apps.api.main import app

pytestmark = pytest.mark.skipif(
    not os.getenv("ACLI_TEST_DATABASE_URL") or not os.getenv("ACLI_TEST_TEMPORAL_ADDRESS"),
    reason="requires PostgreSQL and Temporal integration services",
)


def _b64url_uint(value: int) -> str:
    return (
        base64.urlsafe_b64encode(value.to_bytes((value.bit_length() + 7) // 8, "big"))
        .rstrip(b"=")
        .decode()
    )


def _has_processing_run_status(database_url, organization_id, communication_id, status):
    connection = psycopg2.connect(database_url)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
            )
            cursor.execute(
                "SELECT EXISTS (SELECT 1 FROM processing_runs WHERE organization_id=%s AND communication_id=%s AND status=%s)",
                (str(organization_id), str(communication_id), status),
            )
            return cursor.fetchone()[0]
    finally:
        connection.close()


def test_intelligence_activity_persists_scored_routed_items_once(monkeypatch):
    database_url = os.environ["ACLI_TEST_DATABASE_URL"]
    organization_id, team_id = uuid.uuid4(), uuid.uuid4()
    ingestion_key_id, identity_id, membership_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    credential_secret = secrets.token_urlsafe(32)
    credential = f"{organization_id}.{ingestion_key_id}.{credential_secret}"
    issuer, subject, audience = "https://phase6-issuer.example", f"phase6-{identity_id}", "acli-api"
    source_text = "Need a new sales platform. The existing login page fails."
    payload = {
        "name": "Jordan Example",
        "email": "jordan@example.com",
        "company": "Example Co",
        "message": source_text,
        "consent": True,
    }
    raw_body = json.dumps(payload, separators=(",", ":")).encode()
    policy = {
        "allowed_intents": ["NEW_SALES_LEAD", "BUG_REPORT"],
        "lead_scoring": {
            "unknown_points": {
                "requirement_clarity": 0,
                "budget_information": 5,
                "buying_intent": 0,
                "timeline": 5,
                "company_fit": 0,
                "engagement": 0,
            },
            "points_by_signal": {
                "requirement_clarity": {"requirements_extracted": 20},
                "engagement": {"initial": 10},
            },
        },
        "priority": {
            "rules": [
                {"required_signals": ["NEW_SALES_LEAD"], "priority": "HIGH"},
                {"required_signals": ["BUG_REPORT"], "priority": "MEDIUM"},
            ],
            "fallback": "LOW",
        },
        "routing": {
            "team_by_intent": {
                "NEW_SALES_LEAD": str(team_id),
                "BUG_REPORT": str(team_id),
            }
        },
        "sla": {
            "targets_by_priority": {
                priority: {
                    "first_response_seconds": 3600,
                    "resolution_seconds": 86400,
                    "escalation_seconds": 7200,
                }
                for priority in ("HIGH", "MEDIUM", "LOW", "CRITICAL")
            }
        },
    }
    connection = psycopg2.connect(database_url)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
            )
            cursor.execute(
                "INSERT INTO organizations (id, name, slug, settings) VALUES (%s, %s, %s, %s::json)",
                (
                    str(organization_id),
                    "Intelligence Activity Test",
                    f"intel-{organization_id}",
                    json.dumps({"acli": {"intelligence": policy}}),
                ),
            )
            cursor.execute(
                "INSERT INTO teams (id, organization_id, name, slug) VALUES (%s, %s, 'Sales and Support', 'sales-support')",
                (str(team_id), str(organization_id)),
            )
            cursor.execute(
                "INSERT INTO ingestion_keys (id, organization_id, key_hash, label) VALUES (%s, %s, %s, 'phase 6 acceptance')",
                (
                    str(ingestion_key_id),
                    str(organization_id),
                    hashlib.sha256(credential_secret.encode()).hexdigest(),
                ),
            )
            cursor.execute(
                "INSERT INTO identities (id, issuer, subject) VALUES (%s, %s, %s)",
                (str(identity_id), issuer, subject),
            )
            cursor.execute(
                "INSERT INTO organization_memberships (id, organization_id, identity_id, is_organization_admin) VALUES (%s, %s, %s, true)",
                (str(membership_id), str(organization_id), str(identity_id)),
            )
        connection.commit()
    finally:
        connection.close()

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")
    public_numbers = private_key.public_key().public_numbers()
    jwks = {
        "keys": [
            {
                "kty": "RSA",
                "kid": "phase6-key",
                "use": "sig",
                "alg": "RS256",
                "n": _b64url_uint(public_numbers.n),
                "e": _b64url_uint(public_numbers.e),
            }
        ]
    }
    now = int(time.time())
    token = jwt.encode(
        {"iss": issuer, "sub": subject, "aud": audience, "iat": now, "exp": now + 300},
        private_pem,
        algorithm="RS256",
        headers={"kid": "phase6-key"},
    )

    async def load_metadata(*_args):
        return {"issuer": issuer}, jwks

    monkeypatch.setattr(auth, "_load_oidc_metadata", load_metadata)
    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: SimpleNamespace(
            auth_provider="oidc",
            oidc_issuer=issuer,
            oidc_client_id=audience,
            oidc_discovery_url=None,
        ),
    )
    from apps.api.routers import communications

    async def no_rate_limit(**_kwargs):
        return None

    monkeypatch.setattr(communications, "check_ingestion_rate_limit", no_rate_limit)
    try:
        with TestClient(app) as client:
            ingested = client.post(
                "/api/v1/communications",
                headers={
                    "X-ACLI-Ingestion-Key": credential,
                    "Idempotency-Key": "phase-6-intake-1",
                    "Content-Type": "application/json",
                },
                content=raw_body,
            )
            assert ingested.status_code == 202, ingested.text
            communication_id = uuid.UUID(ingested.json()["communication_id"])
            workflow_input = CommunicationWorkflowInput(
                organization_id=str(organization_id),
                communication_id=str(communication_id),
                pipeline_version="test-v1",
            )

            async def process_asynchronously():
                from time import monotonic

                from tests.temporal_crash_workflow import CrashRecoveryAcceptanceWorkflow

                await dispose_engine()
                temporal = await Client.connect(
                    target_host=os.environ["ACLI_TEST_TEMPORAL_ADDRESS"], namespace="default"
                )
                task_queue = f"acli-process-kill-{communication_id}"
                entered_marker = os.path.join(
                    tempfile.gettempdir(), f"acli-worker-{communication_id}.entered"
                )
                if os.path.exists(entered_marker):
                    os.unlink(entered_marker)
                handle = await temporal.start_workflow(
                    CrashRecoveryAcceptanceWorkflow.run,
                    workflow_input,
                    id=workflow_id_for_communication(workflow_input),
                    task_queue=task_queue,
                )
                child_environment = os.environ.copy()
                worker_process = None
                try:
                    worker_process = await asyncio.create_subprocess_exec(
                        sys.executable,
                        "-m",
                        "tests.temporal_worker_process",
                        task_queue,
                        str(organization_id),
                        str(communication_id),
                        "blocking",
                        entered_marker,
                        cwd=os.getcwd(),
                        env=child_environment,
                        stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL,
                    )
                    deadline = monotonic() + 45
                    while monotonic() < deadline:
                        provider_entered = os.path.exists(entered_marker)
                        run_is_active = await asyncio.to_thread(
                            _has_processing_run_status,
                            database_url,
                            organization_id,
                            communication_id,
                            "running",
                        )
                        if provider_entered and run_is_active:
                            break
                        if worker_process.returncode is not None:
                            raise AssertionError(
                                "first worker process exited before starting activity"
                            )
                        await asyncio.sleep(0.1)
                    else:
                        raise AssertionError("first worker never reserved a processing run")

                    # Kill the standalone worker while analysis is inside the
                    # provider call; Temporal must time out and retry it elsewhere.
                    worker_process.terminate()
                    await asyncio.wait_for(worker_process.wait(), timeout=10)
                    worker_process = await asyncio.create_subprocess_exec(
                        sys.executable,
                        "-m",
                        "tests.temporal_worker_process",
                        task_queue,
                        str(organization_id),
                        str(communication_id),
                        "healthy",
                        entered_marker,
                        cwd=os.getcwd(),
                        env=child_environment,
                        stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL,
                    )
                    return await asyncio.wait_for(handle.result(), timeout=60)
                finally:
                    if worker_process is not None and worker_process.returncode is None:
                        worker_process.terminate()
                        await asyncio.wait_for(worker_process.wait(), timeout=10)
                    if os.path.exists(entered_marker):
                        os.unlink(entered_marker)
                    await dispose_engine()

            workflow_result = client.portal.call(process_asynchronously)
            assert workflow_result.status == "preprocessed"
            assert workflow_result.intelligence_status == "succeeded"
            first = client.portal.call(analyze_communication_activity, workflow_input)
            assert first["status"] == "succeeded"
            assert tuple(first["work_item_ids"]) == workflow_result.work_item_ids
            assert len(first["work_item_ids"]) == 2
            lead_decision = first["decisions"][0]
            assert lead_decision["score"]["total"] == 40
            assert lead_decision["priority"] == "HIGH"
            assert lead_decision["team_id"] == str(team_id)
            connection = psycopg2.connect(database_url)
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
                    )
                    cursor.execute(
                        "SELECT raw_payload_bytes FROM communications WHERE id=%s",
                        (str(communication_id),),
                    )
                    assert bytes(cursor.fetchone()[0]) == raw_body
                    cursor.execute(
                        "SELECT count(*), min(status), max(attempt_count) FROM processing_runs WHERE communication_id=%s",
                        (str(communication_id),),
                    )
                    assert cursor.fetchone() == (1, "succeeded", 2)
                    cursor.execute(
                        "SELECT count(*) FROM assignments WHERE work_item_id IN (%s, %s) AND active",
                        tuple(first["work_item_ids"]),
                    )
                    assert cursor.fetchone() == (2,)
                    cursor.execute(
                        "SELECT count(*) FROM sla_records WHERE work_item_id IN (%s, %s)",
                        tuple(first["work_item_ids"]),
                    )
                    assert cursor.fetchone() == (6,)
            finally:
                connection.close()

            headers = {
                "Authorization": f"Bearer {token}",
                "X-Organization-ID": str(organization_id),
            }
            summary = client.get("/api/v1/dashboard/summary", headers=headers)
            assert summary.status_code == 200
            assert summary.json()["open_work_items"] == 2
            items = client.get("/api/v1/work-items", headers=headers)
            assert items.status_code == 200
            item_id = items.json()[0]["id"]
            detail = client.get(f"/api/v1/work-items/{item_id}", headers=headers)
            assert detail.status_code == 200
            assert detail.json()["evidence"]
            assert detail.json()["assignment"]["team_id"] == str(team_id)
            note = client.post(
                f"/api/v1/work-items/{item_id}/notes",
                headers={**headers, "Idempotency-Key": "phase-6-note-1"},
                json={"body": "Confirmed receipt and started work."},
            )
            assert note.status_code == 201
            for status, version in (
                ("OPEN", 1),
                ("IN_PROGRESS", 2),
                ("RESOLVED", 3),
                ("CLOSED", 4),
            ):
                transition = client.patch(
                    f"/api/v1/work-items/{item_id}/status",
                    headers=headers,
                    json={"status": status, "expected_row_version": version},
                )
                assert transition.status_code == 200, transition.text
            final_detail = client.get(f"/api/v1/work-items/{item_id}", headers=headers)
            assert [entry["to_status"] for entry in final_detail.json()["history"]] == [
                "NEW",
                "OPEN",
                "IN_PROGRESS",
                "RESOLVED",
                "CLOSED",
            ]
            assert final_detail.json()["closed_at"]
            client.portal.call(dispose_engine)
    finally:
        connection = psycopg2.connect(database_url)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('acli.tenant_id', %s, false)", (str(organization_id),)
                )
                cursor.execute("DELETE FROM organizations WHERE id=%s", (str(organization_id),))
            connection.commit()
        finally:
            connection.close()
