"""PostgreSQL tenant-isolation integration test.

Set ACLI_TEST_DATABASE_URL to a migrated database URL for a non-superuser,
non-owner runtime role. All inserted rows are rolled back after the test.
"""

import os
import uuid

import psycopg2
import pytest


@pytest.mark.skipif(
    not os.getenv("ACLI_TEST_DATABASE_URL"),
    reason="requires a dedicated migrated PostgreSQL test database",
)
def test_rls_and_tenant_scoped_foreign_keys():
    conn = psycopg2.connect(os.environ["ACLI_TEST_DATABASE_URL"])
    try:
        with conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """SELECT role.rolsuper, role.rolbypassrls, EXISTS (
                    SELECT 1 FROM pg_class relation
                    WHERE relation.relowner = role.oid AND relation.relrowsecurity
                ) FROM pg_roles role WHERE role.rolname = current_user"""
                )
                assert cursor.fetchone() == (False, False, False)

                tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
                identity_id = str(uuid.uuid4())
                conversation_b = str(uuid.uuid4())
                cursor.execute(
                    "INSERT INTO identities (id, issuer, subject) VALUES (%s, %s, %s)",
                    (identity_id, "https://issuer.example", "shared-subject"),
                )
                for tenant_id, slug in ((tenant_a, "tenant-a-"), (tenant_b, "tenant-b-")):
                    cursor.execute("SELECT set_config('acli.tenant_id', %s, true)", (tenant_id,))
                    cursor.execute(
                        "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                        (tenant_id, slug, slug + tenant_id),
                    )
                    cursor.execute(
                        "INSERT INTO customers (id, organization_id, name) VALUES (%s, %s, %s)",
                        (str(uuid.uuid4()), tenant_id, slug),
                    )
                    cursor.execute(
                        "INSERT INTO organization_memberships (id, organization_id, identity_id) VALUES (%s, %s, %s)",
                        (str(uuid.uuid4()), tenant_id, identity_id),
                    )
                    if tenant_id == tenant_b:
                        cursor.execute(
                            "INSERT INTO conversations (id, organization_id) VALUES (%s, %s)",
                            (conversation_b, tenant_b),
                        )

                for tenant_id, expected in ((tenant_a, "tenant-a-"), (tenant_b, "tenant-b-")):
                    cursor.execute("SELECT set_config('acli.tenant_id', %s, true)", (tenant_id,))
                    cursor.execute("SELECT name FROM organizations")
                    assert [row[0] for row in cursor.fetchall()] == [expected]
                    cursor.execute("SELECT name FROM customers")
                    assert [row[0] for row in cursor.fetchall()] == [expected]
                    cursor.execute(
                        "SELECT organization_id FROM organization_memberships WHERE identity_id = %s",
                        (identity_id,),
                    )
                    assert [str(row[0]) for row in cursor.fetchall()] == [tenant_id]

                cursor.execute("SELECT set_config('acli.tenant_id', %s, true)", (tenant_a,))
                cursor.execute("SAVEPOINT cross_tenant_reference")
                with pytest.raises(psycopg2.errors.ForeignKeyViolation):
                    cursor.execute(
                        "INSERT INTO communications (id, organization_id, conversation_id, channel, message_text, raw_payload) VALUES (%s, %s, %s, 'web_form', 'test', '{}'::json)",
                        (str(uuid.uuid4()), tenant_a, conversation_b),
                    )
                cursor.execute("ROLLBACK TO SAVEPOINT cross_tenant_reference")
                conn.rollback()
    finally:
        conn.rollback()
        conn.close()


@pytest.mark.skipif(
    not os.getenv("ACLI_TEST_DATABASE_URL"),
    reason="requires a dedicated migrated PostgreSQL test database",
)
def test_user_email_uniqueness_is_case_insensitive():
    conn = psycopg2.connect(os.environ["ACLI_TEST_DATABASE_URL"])
    tenant_id = str(uuid.uuid4())
    try:
        with conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT set_config('acli.tenant_id', %s, true)", (tenant_id,))
                cursor.execute(
                    "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                    (tenant_id, "Email uniqueness test", f"email-{tenant_id}"),
                )
                cursor.execute(
                    "INSERT INTO users (id, organization_id, email) VALUES (%s, %s, %s)",
                    (str(uuid.uuid4()), tenant_id, "Person@Example.com"),
                )
                cursor.execute("SAVEPOINT duplicate_email")
                with pytest.raises(psycopg2.errors.UniqueViolation):
                    cursor.execute(
                        "INSERT INTO users (id, organization_id, email) VALUES (%s, %s, %s)",
                        (str(uuid.uuid4()), tenant_id, "person@example.com"),
                    )
                cursor.execute("ROLLBACK TO SAVEPOINT duplicate_email")
                cursor.execute("DELETE FROM organizations WHERE id = %s", (tenant_id,))
    finally:
        conn.rollback()
        conn.close()
