"""Workspace API tests with a signed token and the restricted PostgreSQL role."""

import asyncio
import base64
import os
import time
import uuid
from types import SimpleNamespace

import httpx
import psycopg2
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jose import jwt

import apps.api.dependencies.auth as auth
from apps.api.main import app

pytestmark = pytest.mark.skipif(
    not os.getenv("ACLI_TEST_DATABASE_URL"),
    reason="requires a dedicated migrated PostgreSQL test database",
)


def _b64url_uint(value: int) -> str:
    return (
        base64.urlsafe_b64encode(value.to_bytes((value.bit_length() + 7) // 8, "big"))
        .rstrip(b"=")
        .decode()
    )


def test_workspace_api_authorizes_membership_and_denies_other_tenant(monkeypatch):
    database_url = os.environ["ACLI_TEST_DATABASE_URL"]
    issuer, subject, audience = "https://workspace-issuer.example", "workspace-user", "acli-api"
    tenant_id, identity_id, role_id = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    membership_id = str(uuid.uuid4())
    reviewer_identity_id, reviewer_membership_id = str(uuid.uuid4()), str(uuid.uuid4())
    communication_id, work_item_id = str(uuid.uuid4()), str(uuid.uuid4())
    slug = f"workspace-{tenant_id}"

    conn = psycopg2.connect(database_url)
    try:
        with conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO identities (id, issuer, subject) VALUES (%s, %s, %s)",
                    (identity_id, issuer, subject),
                )
                cursor.execute(
                    "INSERT INTO identities (id, issuer, subject) VALUES (%s, %s, %s)",
                    (reviewer_identity_id, issuer, "workspace-reviewer"),
                )
                cursor.execute("SELECT set_config('acli.tenant_id', %s, true)", (tenant_id,))
                cursor.execute(
                    "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                    (tenant_id, "Workspace Test", slug),
                )
                cursor.execute(
                    "INSERT INTO roles (id, organization_id, name, slug, permissions) VALUES (%s, %s, 'Membership Reader', %s, '[\"memberships:read\"]'::json)",
                    (role_id, tenant_id, f"membership-reader-{tenant_id}"),
                )
                cursor.execute(
                    "INSERT INTO organization_memberships (id, organization_id, identity_id, is_organization_admin) VALUES (%s, %s, %s, true)",
                    (membership_id, tenant_id, identity_id),
                )
                cursor.execute(
                    "INSERT INTO organization_memberships (id, organization_id, identity_id, is_organization_admin) VALUES (%s, %s, %s, true)",
                    (reviewer_membership_id, tenant_id, reviewer_identity_id),
                )
                cursor.execute(
                    """INSERT INTO communications
                       (id, organization_id, channel, message_text, raw_payload)
                       VALUES (%s, %s, 'web_form', 'test request', '{}'::json)""",
                    (communication_id, tenant_id),
                )
                cursor.execute(
                    """INSERT INTO work_items
                       (id, organization_id, item_type, intent_code, intent_position,
                        origin_communication_id, idempotency_key)
                       VALUES (%s, %s, 'LEAD', 'NEW_SALES_LEAD', 0, %s, %s)""",
                    (work_item_id, tenant_id, communication_id, uuid.uuid4().hex * 2),
                )
    finally:
        conn.close()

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
                "kid": "workspace-key",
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
        headers={"kid": "workspace-key"},
    )
    reviewer_token = jwt.encode(
        {"iss": issuer, "sub": "workspace-reviewer", "aud": audience, "iat": now, "exp": now + 300},
        private_pem,
        algorithm="RS256",
        headers={"kid": "workspace-key"},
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

    try:
        with TestClient(app) as client:
            headers = {"Authorization": f"Bearer {token}", "X-Organization-ID": tenant_id}
            response = client.get("/api/v1/organizations/current", headers=headers)
            assert response.status_code == 200
            assert response.json() == {
                "id": tenant_id,
                "name": "Workspace Test",
                "slug": slug,
                "membership_status": "active",
                "is_organization_admin": True,
            }

            correlation_id = "phase2-validation-correlation"
            invalid_query = client.get(
                "/api/v1/work-items?limit=0",
                headers={**headers, "X-Correlation-ID": correlation_id},
            )
            assert invalid_query.status_code == 422
            assert invalid_query.headers["X-Correlation-ID"] == correlation_id
            assert invalid_query.json() == {
                "error": {
                    "code": "validation_error",
                    "message": "Request validation failed.",
                    "correlation_id": correlation_id,
                    "detail": {},
                }
            }

            members_response = client.get("/api/v1/memberships", headers=headers)
            assert members_response.status_code == 200
            assert subject in {member["subject"] for member in members_response.json()}

            communications_response = client.get("/api/v1/communications/inbox", headers=headers)
            assert communications_response.status_code == 200
            assert communications_response.json()[0]["communication_id"] == communication_id
            summary_response = client.get("/api/v1/dashboard/summary", headers=headers)
            assert summary_response.status_code == 200
            assert summary_response.json()["open_work_items"] == 1
            assert summary_response.json()["communications_last_7_days"] == 1

            work_items_response = client.get("/api/v1/work-items", headers=headers)
            assert work_items_response.status_code == 200
            assert [item["id"] for item in work_items_response.json()] == [work_item_id]
            transition = client.patch(
                f"/api/v1/work-items/{work_item_id}/status",
                headers=headers,
                json={"status": "OPEN", "expected_row_version": 1},
            )
            assert transition.status_code == 200
            assert transition.json()["status"] == "OPEN"
            assert transition.json()["row_version"] == 2
            assigned = client.put(
                f"/api/v1/work-items/{work_item_id}/assignment",
                headers=headers,
                json={
                    "assignee_membership_id": membership_id,
                    "expected_row_version": 2,
                    "reason": "Pilot assignment",
                },
            )
            assert assigned.status_code == 200
            assert assigned.json()["assignee_membership_id"] == membership_id
            note_headers = {**headers, "Idempotency-Key": "work-note-1"}
            note = client.post(
                f"/api/v1/work-items/{work_item_id}/notes",
                headers=note_headers,
                json={"body": "Contacted the customer and confirmed the request."},
            )
            assert note.status_code == 201
            note_retry = client.post(
                f"/api/v1/work-items/{work_item_id}/notes",
                headers=note_headers,
                json={"body": "Contacted the customer and confirmed the request."},
            )
            assert note_retry.status_code == 201
            assert note_retry.json()["id"] == note.json()["id"]
            note_collision = client.post(
                f"/api/v1/work-items/{work_item_id}/notes",
                headers=note_headers,
                json={"body": "Different content"},
            )
            assert note_collision.status_code == 409
            stale_assignment = client.put(
                f"/api/v1/work-items/{work_item_id}/assignment",
                headers=headers,
                json={
                    "assignee_membership_id": membership_id,
                    "expected_row_version": 2,
                    "reason": "Stale request",
                },
            )
            assert stale_assignment.status_code == 409
            missing_reason = client.patch(
                f"/api/v1/work-items/{work_item_id}/status",
                headers=headers,
                json={"status": "CANCELLED", "expected_row_version": 3},
            )
            assert missing_reason.status_code == 400
            detail = client.get(f"/api/v1/work-items/{work_item_id}", headers=headers)
            assert detail.status_code == 200
            assert [event["to_status"] for event in detail.json()["history"]] == ["OPEN"]
            assert [entry["body"] for entry in detail.json()["notes"]] == [
                "Contacted the customer and confirmed the request."
            ]
            transition_in_progress = client.patch(
                f"/api/v1/work-items/{work_item_id}/status",
                headers=headers,
                json={"status": "IN_PROGRESS", "expected_row_version": 3},
            )
            assert transition_in_progress.status_code == 200
            resolved = client.patch(
                f"/api/v1/work-items/{work_item_id}/status",
                headers=headers,
                json={"status": "RESOLVED", "expected_row_version": 4, "reason": "Completed"},
            )
            assert resolved.status_code == 200
            closed = client.patch(
                f"/api/v1/work-items/{work_item_id}/status",
                headers=headers,
                json={"status": "CLOSED", "expected_row_version": 5},
            )
            assert closed.status_code == 200
            assert closed.json()["closed_at"]

            manual_payload = {
                "communication_id": communication_id,
                "item_type": "GENERAL_REQUEST",
                "intent_code": "GENERAL_ENQUIRY",
                "title": "Manual work item",
                "description": "Created by an authorized employee",
            }
            manual = client.post(
                "/api/v1/work-items",
                headers={**headers, "Idempotency-Key": "manual-1"},
                json=manual_payload,
            )
            assert manual.status_code == 201, manual.text
            manual_retry = client.post(
                "/api/v1/work-items",
                headers={**headers, "Idempotency-Key": "manual-1"},
                json=manual_payload,
            )
            assert manual_retry.status_code == 201
            assert manual_retry.json()["id"] == manual.json()["id"]
            collision = client.post(
                "/api/v1/work-items",
                headers={**headers, "Idempotency-Key": "manual-1"},
                json={**manual_payload, "title": "Different request"},
            )
            assert collision.status_code == 409

            approval = client.post(
                "/api/v1/approvals",
                headers=headers,
                json={
                    "work_item_id": work_item_id,
                    "action_type": "discount",
                    "discount_percent": 20,
                    "reason": "Pilot pricing proposal",
                },
            )
            assert approval.status_code == 201
            approval_id = approval.json()["id"]
            self_approval = client.post(
                f"/api/v1/approvals/{approval_id}/decision",
                headers=headers,
                json={"decision": "approved", "expected_action_version": 1},
            )
            assert self_approval.status_code == 403
            reviewer_headers = {
                "Authorization": f"Bearer {reviewer_token}",
                "X-Organization-ID": tenant_id,
            }
            decided = client.post(
                f"/api/v1/approvals/{approval_id}/decision",
                headers=reviewer_headers,
                json={"decision": "approved", "expected_action_version": 1},
            )
            assert decided.status_code == 200
            assert decided.json()["status"] == "approved"
            replay_decision = client.post(
                f"/api/v1/approvals/{approval_id}/decision",
                headers=reviewer_headers,
                json={"decision": "rejected", "expected_action_version": 1},
            )
            assert replay_decision.status_code == 409

            update = psycopg2.connect(database_url)
            try:
                with update:
                    with update.cursor() as cursor:
                        cursor.execute(
                            "SELECT set_config('acli.tenant_id', %s, true)", (tenant_id,)
                        )
                        cursor.execute(
                            "UPDATE organization_memberships SET is_organization_admin = false, role_id = %s WHERE organization_id = %s AND identity_id = %s",
                            (role_id, tenant_id, identity_id),
                        )
            finally:
                update.close()
            role_granted = client.get("/api/v1/memberships", headers=headers)
            assert role_granted.status_code == 200

            update = psycopg2.connect(database_url)
            try:
                with update:
                    with update.cursor() as cursor:
                        cursor.execute(
                            "SELECT set_config('acli.tenant_id', %s, true)", (tenant_id,)
                        )
                        cursor.execute(
                            "UPDATE organization_memberships SET role_id = NULL WHERE organization_id = %s AND identity_id = %s",
                            (tenant_id, identity_id),
                        )
            finally:
                update.close()
            role_denied = client.get("/api/v1/memberships", headers=headers)
            assert role_denied.status_code == 403
            work_item_role_denied = client.get("/api/v1/work-items", headers=headers)
            assert work_item_role_denied.status_code == 403
            communication_role_denied = client.get("/api/v1/communications/inbox", headers=headers)
            assert communication_role_denied.status_code == 403
            dashboard_role_denied = client.get("/api/v1/dashboard/summary", headers=headers)
            assert dashboard_role_denied.status_code == 403
            assignment_role_denied = client.put(
                f"/api/v1/work-items/{work_item_id}/assignment",
                headers=headers,
                json={
                    "assignee_membership_id": membership_id,
                    "expected_row_version": 3,
                    "reason": "No permission",
                },
            )
            assert assignment_role_denied.status_code == 403
            work_item_create_denied = client.post(
                "/api/v1/work-items",
                headers={**headers, "Idempotency-Key": "role-denied"},
                json=manual_payload,
            )
            assert work_item_create_denied.status_code == 403

            other_tenant = str(uuid.uuid4())
            denied = client.get(
                "/api/v1/organizations/current",
                headers={**headers, "X-Organization-ID": other_tenant},
            )
            assert denied.status_code == 403
            cross_tenant_item = client.get(
                f"/api/v1/work-items/{work_item_id}",
                headers={**headers, "X-Organization-ID": other_tenant},
            )
            assert cross_tenant_item.status_code == 403
    finally:
        cleanup = psycopg2.connect(database_url)
        try:
            with cleanup:
                with cleanup.cursor() as cursor:
                    cursor.execute("SELECT set_config('acli.tenant_id', %s, true)", (tenant_id,))
                    cursor.execute("DELETE FROM organizations WHERE id = %s", (tenant_id,))
                    cursor.execute("DELETE FROM identities WHERE id = %s", (identity_id,))
                    cursor.execute("DELETE FROM identities WHERE id = %s", (reviewer_identity_id,))
        finally:
            cleanup.close()


def test_concurrent_workspace_requests_keep_tenant_context_isolated(monkeypatch):
    database_url = os.environ["ACLI_TEST_DATABASE_URL"]
    issuer, subject, audience = (
        "https://concurrent-issuer.example",
        f"concurrent-{uuid.uuid4()}",
        "acli-api",
    )
    tenant_a, tenant_b, identity_id = (str(uuid.uuid4()) for _ in range(3))
    membership_a, membership_b = str(uuid.uuid4()), str(uuid.uuid4())
    tenant_data = (
        (tenant_a, "Tenant A", f"tenant-a-{tenant_a}"),
        (tenant_b, "Tenant B", f"tenant-b-{tenant_b}"),
    )

    connection = psycopg2.connect(database_url)
    try:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO identities (id, issuer, subject) VALUES (%s, %s, %s)",
                    (identity_id, issuer, subject),
                )
                for tenant_id, name, slug in tenant_data:
                    cursor.execute("SELECT set_config('acli.tenant_id', %s, true)", (tenant_id,))
                    cursor.execute(
                        "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                        (tenant_id, name, slug),
                    )
                    membership_id = membership_a if tenant_id == tenant_a else membership_b
                    cursor.execute(
                        "INSERT INTO organization_memberships (id, organization_id, identity_id, is_organization_admin) VALUES (%s, %s, %s, true)",
                        (membership_id, tenant_id, identity_id),
                    )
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
                "kid": "concurrent-key",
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
        headers={"kid": "concurrent-key"},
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

    async def request_workspaces():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://acli.test"
        ) as client:

            async def request(tenant_id: str, expected_name: str):
                response = await client.get(
                    "/api/v1/organizations/current",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "X-Organization-ID": tenant_id,
                    },
                )
                assert response.status_code == 200, response.text
                return response.json()["name"], expected_name

            return await asyncio.gather(
                *(
                    request(tenant_id, name)
                    for _ in range(12)
                    for tenant_id, name, _slug in tenant_data
                )
            )

    try:
        results = asyncio.run(request_workspaces())
        assert all(actual == expected for actual, expected in results)
    finally:
        cleanup = psycopg2.connect(database_url)
        try:
            with cleanup:
                with cleanup.cursor() as cursor:
                    for tenant_id, _name, _slug in tenant_data:
                        cursor.execute(
                            "SELECT set_config('acli.tenant_id', %s, true)", (tenant_id,)
                        )
                        cursor.execute("DELETE FROM organizations WHERE id = %s", (tenant_id,))
                    cursor.execute("DELETE FROM identities WHERE id = %s", (identity_id,))
        finally:
            cleanup.close()
