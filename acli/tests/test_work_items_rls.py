"""RLS and tenant-owned references for durable work-item tables."""

import os
import uuid

import psycopg2
import pytest

_TENANT_TABLES = (
    "work_items",
    "work_item_communications",
    "work_item_status_history",
    "assignments",
    "sla_records",
    "workflow_executions",
    "approvals",
)


@pytest.mark.skipif(
    not os.getenv("ACLI_TEST_DATABASE_URL"),
    reason="requires migrated PostgreSQL and a restricted app role",
)
def test_work_items_are_tenant_isolated_with_tenant_scoped_references():
    tenant_a, tenant_b = uuid.uuid4(), uuid.uuid4()
    comm_a, comm_b = uuid.uuid4(), uuid.uuid4()
    item_a, item_b = uuid.uuid4(), uuid.uuid4()
    history_a, approval_a = uuid.uuid4(), uuid.uuid4()
    identity_a, membership_a = uuid.uuid4(), uuid.uuid4()
    with psycopg2.connect(os.environ["ACLI_TEST_DATABASE_URL"]) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT role.rolsuper, role.rolbypassrls, EXISTS (
                    SELECT 1 FROM pg_class relation
                    WHERE relation.relowner = role.oid AND relation.relrowsecurity
                ) FROM pg_roles role WHERE role.rolname = current_user"""
            )
            assert cursor.fetchone() == (False, False, False)
            cursor.execute(
                "INSERT INTO identities (id, issuer, subject) VALUES (%s, %s, %s)",
                (str(identity_a), "https://work-item-test.example", str(identity_a)),
            )

            for tenant_id, communication_id, item_id, name in (
                (tenant_a, comm_a, item_a, "work-a"),
                (tenant_b, comm_b, item_b, "work-b"),
            ):
                cursor.execute("SELECT set_config('acli.tenant_id', %s, true)", (str(tenant_id),))
                cursor.execute(
                    "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
                    (str(tenant_id), name, f"{name}-{tenant_id}"),
                )
                cursor.execute(
                    """INSERT INTO communications
                       (id, organization_id, channel, message_text, raw_payload)
                       VALUES (%s, %s, 'web_form', 'test', '{}'::json)""",
                    (str(communication_id), str(tenant_id)),
                )
                cursor.execute(
                    """INSERT INTO work_items
                       (id, organization_id, item_type, intent_code, intent_position,
                        origin_communication_id, idempotency_key)
                       VALUES (%s, %s, 'LEAD', 'NEW_SALES_LEAD', 0, %s, %s)""",
                    (str(item_id), str(tenant_id), str(communication_id), uuid.uuid4().hex * 2),
                )
                if tenant_id == tenant_a:
                    cursor.execute(
                        "INSERT INTO organization_memberships (id, organization_id, identity_id) VALUES (%s, %s, %s)",
                        (str(membership_a), str(tenant_a), str(identity_a)),
                    )
                    cursor.execute(
                        "INSERT INTO work_item_status_history (id, organization_id, work_item_id, to_status) VALUES (%s, %s, %s, 'NEW')",
                        (str(history_a), str(tenant_a), str(item_a)),
                    )
                    cursor.execute(
                        """INSERT INTO approvals
                           (id, organization_id, work_item_id, action_version, action_type,
                            action_payload, requested_by_membership_id)
                           VALUES (%s, %s, %s, 1, 'proposal', '{}'::json, %s)""",
                        (str(approval_a), str(tenant_a), str(item_a), str(membership_a)),
                    )

            for table in _TENANT_TABLES:
                cursor.execute(
                    """SELECT c.relrowsecurity, c.relforcerowsecurity,
                              EXISTS (SELECT 1 FROM pg_policies p
                                      WHERE p.schemaname = current_schema()
                                        AND p.tablename = c.relname
                                        AND p.policyname = 'tenant_isolation')
                       FROM pg_class c WHERE c.relname = %s""",
                    (table,),
                )
                assert cursor.fetchone() == (True, True, True), table

            cursor.execute("SELECT set_config('acli.tenant_id', %s, true)", (str(tenant_a),))
            cursor.execute("SELECT id::text FROM work_items ORDER BY id")
            assert [row[0] for row in cursor.fetchall()] == [str(item_a)]

            cursor.execute("SAVEPOINT cross_tenant_item_insert")
            with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                cursor.execute(
                    """INSERT INTO work_items
                       (id, organization_id, item_type, intent_code, intent_position,
                        origin_communication_id, idempotency_key)
                       VALUES (%s, %s, 'LEAD', 'NEW_SALES_LEAD', 1, %s, %s)""",
                    (str(uuid.uuid4()), str(tenant_b), str(comm_b), uuid.uuid4().hex * 2),
                )
            cursor.execute("ROLLBACK TO SAVEPOINT cross_tenant_item_insert")

            cursor.execute("SAVEPOINT cross_tenant_origin_reference")
            with pytest.raises(psycopg2.errors.ForeignKeyViolation):
                cursor.execute(
                    """INSERT INTO work_items
                       (id, organization_id, item_type, intent_code, intent_position,
                        origin_communication_id, idempotency_key)
                       VALUES (%s, %s, 'LEAD', 'NEW_SALES_LEAD', 1, %s, %s)""",
                    (str(uuid.uuid4()), str(tenant_a), str(comm_b), uuid.uuid4().hex * 2),
                )
            cursor.execute("ROLLBACK TO SAVEPOINT cross_tenant_origin_reference")

            cursor.execute("SAVEPOINT mutate_status_history")
            with pytest.raises(psycopg2.errors.ObjectNotInPrerequisiteState):
                cursor.execute(
                    "UPDATE work_item_status_history SET reason='tamper' WHERE id=%s",
                    (str(history_a),),
                )
            cursor.execute("ROLLBACK TO SAVEPOINT mutate_status_history")

            cursor.execute("SAVEPOINT delete_status_history")
            with pytest.raises(psycopg2.errors.ObjectNotInPrerequisiteState):
                cursor.execute(
                    "DELETE FROM work_item_status_history WHERE id=%s", (str(history_a),)
                )
            cursor.execute("ROLLBACK TO SAVEPOINT delete_status_history")

            cursor.execute("SAVEPOINT mutate_approval_action")
            with pytest.raises(psycopg2.errors.ObjectNotInPrerequisiteState):
                cursor.execute(
                    "UPDATE approvals SET action_payload='{\"tamper\":true}'::json WHERE id=%s",
                    (str(approval_a),),
                )
            cursor.execute("ROLLBACK TO SAVEPOINT mutate_approval_action")
        connection.rollback()
