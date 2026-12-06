"""Outbox dispatcher retry and tenant boundary tests."""

import asyncio
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from acli.core.tenancy import clear_tenant, set_tenant
from acli.outbox.dispatcher import dispatch_pending_events


class FakeSession:
    def __init__(self, events):
        self.events = events
        self.commits = 0

    async def scalars(self, _statement):
        return SimpleNamespace(all=lambda: self.events)

    async def commit(self):
        self.commits += 1


class FakePublisher:
    async def publish(self, _event):
        return "1-0"


class FailedPublisher:
    async def publish(self, _event):
        raise ConnectionError("provider detail is not persisted")


def _event(organization_id):
    return SimpleNamespace(
        id=uuid.uuid4(),
        organization_id=organization_id,
        status="pending",
        attempts=0,
        available_at=datetime.now(timezone.utc),
    )


def test_dispatch_marks_event_published_for_active_tenant():
    tenant_id = uuid.uuid4()
    event, session = _event(tenant_id), FakeSession([])
    session.events = [event]
    set_tenant(str(tenant_id))
    try:
        assert asyncio.run(dispatch_pending_events(session, FakePublisher())) == (1, 0)
        assert event.status == "published"
        assert event.attempts == 1
        assert session.commits == 1
    finally:
        clear_tenant()


def test_dispatch_schedules_retry_without_leaking_provider_error():
    tenant_id = uuid.uuid4()
    event, session = _event(tenant_id), FakeSession([])
    session.events = [event]
    set_tenant(str(tenant_id))
    try:
        published, retried = asyncio.run(dispatch_pending_events(session, FailedPublisher()))
        assert (published, retried) == (0, 1)
        assert event.status == "pending"
        assert event.attempts == 1
        assert (event.available_at - datetime.now(timezone.utc)).total_seconds() > 0
        assert session.commits == 1
    finally:
        clear_tenant()


def test_dispatch_rejects_cross_tenant_result():
    set_tenant(str(uuid.uuid4()))
    try:
        with pytest.raises(RuntimeError, match="outside the active tenant"):
            asyncio.run(
                dispatch_pending_events(FakeSession([_event(uuid.uuid4())]), FakePublisher())
            )
    finally:
        clear_tenant()
