"""Redis consumer acknowledgement and dead-letter behavior tests."""

import asyncio
import json

from redis.asyncio import Redis

import acli.event_queue.redis_consumer as consumer_module
from acli.outbox.consumer import CommunicationEvent, InvalidQueueEvent


class FakeRedis:
    def __init__(self):
        self.acked = []
        self.dead_letters = []
        self.delivery_count = 1

    async def xack(self, _stream, _group, message_id):
        self.acked.append(message_id)

    async def xadd(self, _stream, fields):
        self.dead_letters.append(fields)
        return "1-0"

    async def xpending_range(self, *_args, **_kwargs):
        return [{"times_delivered": self.delivery_count}]

    async def aclose(self):
        return None


def test_invalid_event_is_dead_lettered_before_ack(monkeypatch):
    redis = FakeRedis()
    monkeypatch.setattr(Redis, "from_url", lambda *_args, **_kwargs: redis)
    consumer = consumer_module.RedisStreamConsumer("redis://unused", object())

    def invalid(_fields):
        raise InvalidQueueEvent("invalid")

    monkeypatch.setattr(consumer_module, "parse_communication_event", invalid)
    asyncio.run(consumer._handle("17-0", {"unexpected": "value"}))

    assert redis.acked == ["17-0"]
    assert redis.dead_letters[0]["source_message_id"] == "17-0"
    assert json.loads(redis.dead_letters[0]["fields"]) == {"unexpected": "value"}


def test_transient_processing_error_remains_pending(monkeypatch):
    redis = FakeRedis()
    monkeypatch.setattr(Redis, "from_url", lambda *_args, **_kwargs: redis)
    consumer = consumer_module.RedisStreamConsumer("redis://unused", object())
    event = CommunicationEvent(
        event_id="11111111-1111-1111-1111-111111111111",
        organization_id="22222222-2222-2222-2222-222222222222",
        event_type="communication.received",
        payload={"communication_id": "33333333-3333-3333-3333-333333333333"},
    )
    monkeypatch.setattr(consumer_module, "parse_communication_event", lambda _fields: event)

    async def fail_transiently(_event, _client):
        raise ConnectionError("database unavailable")

    monkeypatch.setattr(consumer_module, "process_communication_event", fail_transiently)
    asyncio.run(consumer._handle("18-0", {"event_id": str(event.event_id)}))

    assert redis.acked == []
    assert redis.dead_letters == []


def test_transient_error_is_dead_lettered_after_delivery_limit(monkeypatch):
    redis = FakeRedis()
    redis.delivery_count = 3
    monkeypatch.setattr(Redis, "from_url", lambda *_args, **_kwargs: redis)
    consumer = consumer_module.RedisStreamConsumer("redis://unused", object(), max_deliveries=3)
    event = CommunicationEvent(
        event_id="11111111-1111-1111-1111-111111111111",
        organization_id="22222222-2222-2222-2222-222222222222",
        event_type="communication.received",
        payload={"communication_id": "33333333-3333-3333-3333-333333333333"},
    )
    monkeypatch.setattr(consumer_module, "parse_communication_event", lambda _fields: event)

    async def fail_transiently(_event, _client):
        raise ConnectionError("database unavailable")

    monkeypatch.setattr(consumer_module, "process_communication_event", fail_transiently)
    asyncio.run(consumer._handle("19-0", {"event_id": str(event.event_id)}))

    assert redis.acked == ["19-0"]
    assert redis.dead_letters[0]["source_message_id"] == "19-0"
    assert redis.dead_letters[0]["error_type"] == "ConnectionError"
