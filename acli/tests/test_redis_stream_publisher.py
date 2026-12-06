"""Redis Stream payload serialization tests."""

import asyncio
import json
import uuid
from types import SimpleNamespace

from redis.asyncio import Redis

from acli.event_queue.redis_streams import RedisStreamPublisher


def test_redis_stream_publisher_includes_stable_tenant_event_identity(monkeypatch):
    class FakeRedis:
        stream_name = None
        fields = None
        closed = False

        async def xadd(self, stream_name, fields):
            self.stream_name = stream_name
            self.fields = fields
            return "42-0"

        async def aclose(self):
            self.closed = True

    redis = FakeRedis()
    monkeypatch.setattr(Redis, "from_url", lambda *_args, **_kwargs: redis)
    organization_id, event_id = uuid.uuid4(), uuid.uuid4()
    event = SimpleNamespace(
        id=event_id,
        organization_id=organization_id,
        event_type="communication.received",
        payload={"communication_id": "c-1"},
    )
    publisher = RedisStreamPublisher("redis://unused")

    async def publish_and_close():
        result = await publisher.publish(event)
        await publisher.close()
        return result

    assert asyncio.run(publish_and_close()) == "42-0"
    assert redis.stream_name == "acli:events"
    assert redis.fields["event_id"] == str(event_id)
    assert redis.fields["organization_id"] == str(organization_id)
    assert json.loads(redis.fields["payload"]) == event.payload
    assert redis.closed is True
