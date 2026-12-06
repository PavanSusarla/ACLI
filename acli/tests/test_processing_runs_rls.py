"""Processing run rows must follow tenant RLS and communication ownership."""

import os
import uuid

import psycopg2
import pytest


@pytest.mark.skipif(
    not os.getenv("ACLI_TEST_DATABASE_URL"),
    reason="requires a migrated PostgreSQL database and restricted app role",
)
def test_processing_runs_are_tenant_isolated_and_communication_scoped():
    database_url = os.environ["ACLI_TEST_DATABASE_URL"]
    tenant_a, tenant_b = uuid.uuid4(), uuid.uuid4()
    communication_a, communication_b = uuid.uuid4(), uuid.uuid4()
    run_a, run_b = uuid.uuid4(), uuid.uuid4()

    with psycopg2.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT role.rolsuper, role.rolbypassrls, EXISTS (
                    SELECT 1 FROM pg_class relation
                    WHERE relation.relowner = role.oid AND relation.relrowsecurity
                ) FROM pg_roles role WHERE role.rolname = current_user"""
            )
            assert cursor.fetchone() == (False, False, False)

            for tenant_id, communication_id, run_id, name in (
                (tenant_a, communication_a, run_a, "processing-a"),
                (tenant_b, communication_b, run_b, "processing-b"),
            ):
                cursor.execute("SELECT set_config('acli.tenant_id', %s, true)", (str(tenant_id),))
                cursor.execute(
                    "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                    (str(tenant_id), name, f"{name}-{tenant_id}"),
                )
                cursor.execute(
                    """INSERT INTO communications
                       (id, organization_id, channel, message_text, raw_payload)
                       VALUES (%s, %s, 'web_form', 'test communication', '{}'::json)""",
                    (str(communication_id), str(tenant_id)),
                )
                cursor.execute(
                    """INSERT INTO processing_runs
                       (id, organization_id, communication_id, status, schema_version)
                       VALUES (%s, %s, %s, 'succeeded', '1.0')""",
                    (str(run_id), str(tenant_id), str(communication_id)),
                )

            cursor.execute("SELECT set_config('acli.tenant_id', %s, true)", (str(tenant_a),))
            cursor.execute("SELECT id::text FROM processing_runs ORDER BY id")
            assert [row[0] for row in cursor.fetchall()] == [str(run_a)]

            cursor.execute("SAVEPOINT cross_tenant_run_insert")
            with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                cursor.execute(
                    """INSERT INTO processing_runs
                       (id, organization_id, communication_id, status, schema_version)
                       VALUES (%s, %s, %s, 'pending', '1.0')""",
                    (str(uuid.uuid4()), str(tenant_b), str(communication_b)),
                )
            cursor.execute("ROLLBACK TO SAVEPOINT cross_tenant_run_insert")

            cursor.execute("SAVEPOINT cross_tenant_communication_reference")
            with pytest.raises(psycopg2.errors.ForeignKeyViolation):
                cursor.execute(
                    """INSERT INTO processing_runs
                       (id, organization_id, communication_id, status, schema_version)
                       VALUES (%s, %s, %s, 'pending', '1.0')""",
                    (str(uuid.uuid4()), str(tenant_a), str(communication_b)),
                )
            cursor.execute("ROLLBACK TO SAVEPOINT cross_tenant_communication_reference")
