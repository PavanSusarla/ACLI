"""Operator dead-letter commands validate and safely replay stream events."""

import asyncio
import json
import os

import pytest
from redis.asyncio import Redis

from acli.event_queue.redis_consumer import _DEAD_LETTER_STREAM, _STREAM
from acli.outbox.consumer import InvalidQueueEvent
from apps.workers.dead_letters import (
    DeadLetterNotFound,
    DeadLetterReplayConflict,
    DeadLetterReplayNotConfirmed,
    list_dead_letters,
    replay_dead_letter,
)

_EVENT_FIELDS = {
    "event_id": "11111111-1111-1111-1111-111111111111",
    "organization_id": "22222222-2222-2222-2222-222222222222",
    "event_type": "communication.received",
    "payload": json.dumps({"communication_id": "33333333-3333-3333-3333-333333333333"}),
}


class FakePipeline:
    def __init__(self, redis):
        self.redis = redis
        self.commands = []
        self.watched = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def watch(self, _stream):
        self.watched = True

    async def xrange(self, _stream, *, min, max, count):
        return await self.redis.xrange(_stream, min=min, max=max, count=count)

    def multi(self):
        assert self.watched is True

    def xadd(self, stream, fields):
        self.commands.append(("xadd", stream, fields))
        return self

    def xdel(self, stream, entry_id):
        self.commands.append(("xdel", stream, entry_id))
        return self

    async def execute(self):
        assert [command[0] for command in self.commands] == ["xadd", "xdel"]
        assert self.commands[0][1] == _STREAM
        assert self.commands[1][1] == _DEAD_LETTER_STREAM
        self.redis.replayed_fields = self.commands[0][2]
        self.redis.deleted_id = self.commands[1][2]
        return ["21-0", 1]


class FakeRedis:
    def __init__(self, entry_id="20-0", fields=None):
        self.entry_id = entry_id
        self.fields = fields or {
            "source_message_id": "19-0",
            "error_type": "ConnectionError",
            "fields": json.dumps(_EVENT_FIELDS),
        }
        self.replayed_fields = None
        self.deleted_id = None

    async def xrevrange(self, _stream, *, count):
        assert count <= 500
        return [(self.entry_id, self.fields)]

    async def xrange(self, _stream, *, min, max, count):
        if min != self.entry_id or max != self.entry_id or count != 1:
            return []
        return [(self.entry_id, self.fields)]

    def pipeline(self, *, transaction):
        assert transaction is True
        return FakePipeline(self)


def test_list_dead_letters_returns_metadata_without_payload_contents():
    redis = FakeRedis()

    rows = asyncio.run(list_dead_letters(redis))

    assert rows == [
        {
            "dead_letter_id": "20-0",
            "source_message_id": "19-0",
            "error_type": "ConnectionError",
            "event_id": _EVENT_FIELDS["event_id"],
            "organization_id": _EVENT_FIELDS["organization_id"],
            "event_type": "communication.received",
        }
    ]
    assert "payload" not in rows[0]


def test_replay_requires_confirmation_and_preserves_dlq_entry():
    redis = FakeRedis()

    with pytest.raises(DeadLetterReplayNotConfirmed):
        asyncio.run(replay_dead_letter(redis, "20-0", confirmed=False))

    assert redis.deleted_id is None


def test_replay_validates_and_atomically_moves_event():
    redis = FakeRedis()

    stream_id = asyncio.run(replay_dead_letter(redis, "20-0", confirmed=True))

    assert stream_id == "21-0"
    assert redis.replayed_fields == _EVENT_FIELDS
    assert redis.deleted_id == "20-0"


def test_replay_rejects_invalid_message_without_deleting_dlq_entry():
    redis = FakeRedis(fields={"fields": "not-json"})

    with pytest.raises(InvalidQueueEvent, match="valid event"):
        asyncio.run(replay_dead_letter(redis, "20-0", confirmed=True))

    assert redis.deleted_id is None


def test_replay_reports_missing_dead_letter_entry():
    redis = FakeRedis()

    with pytest.raises(DeadLetterNotFound):
        asyncio.run(replay_dead_letter(redis, "99-0", confirmed=True))


def test_replay_reports_concurrent_operator_change(monkeypatch):
    from redis.exceptions import WatchError

    redis = FakeRedis()

    async def conflict(self):
        raise WatchError("entry changed")

    monkeypatch.setattr(FakePipeline, "execute", conflict)
    with pytest.raises(DeadLetterReplayConflict):
        asyncio.run(replay_dead_letter(redis, "20-0", confirmed=True))


@pytest.mark.skipif(
    not os.getenv("ACLI_TEST_REDIS_URL"),
    reason="requires a local Redis service",
)
def test_replay_transaction_moves_entry_in_real_redis():
    from acli.event_queue.redis_consumer import _DEAD_LETTER_STREAM

    async def run():
        redis = Redis.from_url(os.environ["ACLI_TEST_REDIS_URL"], decode_responses=True)
        dead_letter_id = await redis.xadd(
            _DEAD_LETTER_STREAM,
            {
                "source_message_id": "test-source",
                "error_type": "ConnectionError",
                "fields": json.dumps(_EVENT_FIELDS),
            },
        )
        replayed_id = None
        try:
            replayed_id = await replay_dead_letter(redis, dead_letter_id, confirmed=True)
            main_entries = await redis.xrange(_STREAM, min=replayed_id, max=replayed_id, count=1)
            dlq_entries = await redis.xrange(
                _DEAD_LETTER_STREAM,
                min=dead_letter_id,
                max=dead_letter_id,
                count=1,
            )
            assert main_entries[0][1] == _EVENT_FIELDS
            assert dlq_entries == []
        finally:
            if replayed_id:
                await redis.xdel(_STREAM, replayed_id)
            await redis.xdel(_DEAD_LETTER_STREAM, dead_letter_id)
            await redis.aclose()

    asyncio.run(run())
