"""Redis Streams publisher for durable outbox events."""

import json

from redis.asyncio import Redis

from acli.db.models.outbox import OutboxEvent


class RedisStreamPublisher:
    """Publish outbox events to a Redis Stream using stable event IDs."""

    def __init__(self, redis_url: str, stream_name: str = "acli:events") -> None:
        self._redis = Redis.from_url(
            redis_url,
            socket_connect_timeout=2,
            socket_timeout=5,
            decode_responses=True,
        )
        self._stream_name = stream_name

    async def publish(self, event: OutboxEvent) -> str:
        """Append an event. Consumers must deduplicate using event_id."""
        result = await self._redis.xadd(
            self._stream_name,
            {
                "event_id": str(event.id),
                "organization_id": str(event.organization_id),
                "event_type": event.event_type,
                "payload": json.dumps(event.payload, separators=(",", ":")),
            },
        )
        return str(result)

    async def close(self) -> None:
        await self._redis.aclose()
