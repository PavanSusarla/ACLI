"""Redis Streams consumer group for communication ingestion events."""

import asyncio
import json
import socket
import uuid
from typing import Any, cast

from redis.asyncio import Redis
from redis.exceptions import ResponseError
from temporalio.client import Client

from acli.core.logging import get_logger
from acli.outbox.consumer import (
    InvalidQueueEvent,
    parse_communication_event,
    process_communication_event,
)

logger = get_logger("acli.event_consumer")
_STREAM = "acli:events"
_GROUP = "acli:communication-ingestion"
_DEAD_LETTER_STREAM = "acli:events:dead-letter"


class RedisStreamConsumer:
    """Read, validate, process, and acknowledge events with retry safety."""

    def __init__(
        self,
        redis_url: str,
        temporal_client: Client,
        *,
        max_deliveries: int = 5,
        stream_name: str = _STREAM,
        group_name: str = _GROUP,
        dead_letter_stream: str = _DEAD_LETTER_STREAM,
    ) -> None:
        if max_deliveries < 1:
            raise ValueError("max_deliveries must be at least 1")
        self._redis = Redis.from_url(
            redis_url,
            socket_connect_timeout=2,
            socket_timeout=10,
            decode_responses=True,
        )
        self._consumer_name = f"{socket.gethostname()}-{uuid.uuid4()}"
        self._temporal_client = temporal_client
        self._max_deliveries = max_deliveries
        self._stream_name = stream_name
        self._group_name = group_name
        self._dead_letter_stream = dead_letter_stream

    async def ensure_group(self) -> None:
        try:
            await self._redis.xgroup_create(
                self._stream_name,
                self._group_name,
                id="0-0",
                mkstream=True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def _dead_letter(self, message_id: str, fields: dict[str, str], error: Exception) -> None:
        await self._redis.xadd(
            self._dead_letter_stream,
            {
                "source_message_id": message_id,
                "error_type": type(error).__name__,
                "fields": json.dumps(fields, separators=(",", ":")),
            },
        )
        await self._redis.xack(self._stream_name, self._group_name, message_id)
        logger.error(
            "event_dead_lettered",
            source_message_id=message_id,
            error_type=type(error).__name__,
        )

    async def _handle(self, message_id: str, fields: dict[str, str]) -> None:
        try:
            event = parse_communication_event(fields)
            newly_processed = await process_communication_event(event, self._temporal_client)
        except InvalidQueueEvent as exc:
            await self._dead_letter(message_id, fields, exc)
            return
        except Exception as exc:
            # Leave transient failures pending until Redis reports the delivery limit.
            try:
                pending = await self._redis.xpending_range(
                    self._stream_name,
                    self._group_name,
                    min=message_id,
                    max=message_id,
                    count=1,
                )
            except Exception as pending_exc:
                logger.error(
                    "event_delivery_count_failed",
                    source_message_id=message_id,
                    error_type=type(pending_exc).__name__,
                )
                return
            delivery_count = int(pending[0].get("times_delivered", 1)) if pending else 1
            if delivery_count >= self._max_deliveries:
                await self._dead_letter(message_id, fields, exc)
                return
            logger.warning(
                "event_processing_deferred",
                source_message_id=message_id,
                error_type=type(exc).__name__,
                delivery_count=delivery_count,
                max_deliveries=self._max_deliveries,
            )
            return

        await self._redis.xack(self._stream_name, self._group_name, message_id)
        logger.info(
            "event_processed" if newly_processed else "event_duplicate_acknowledged",
            event_id=str(event.event_id),
            organization_id=str(event.organization_id),
        )

    async def run(self) -> None:
        await self.ensure_group()
        while True:
            try:
                # Recover messages left pending by a dead consumer.
                claimed: Any = await self._redis.xautoclaim(
                    self._stream_name,
                    self._group_name,
                    self._consumer_name,
                    min_idle_time=30_000,
                    start_id="0-0",
                    count=50,
                )
                messages: Any = claimed[1] if len(claimed) > 1 else []
                if not messages:
                    response: Any = await self._redis.xreadgroup(
                        self._group_name,
                        self._consumer_name,
                        {self._stream_name: ">"},
                        count=50,
                        block=5_000,
                    )
                    messages = response[0][1] if response else []
                for message_id, fields in messages:
                    await self._handle(cast(str, message_id), cast(dict[str, str], fields))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error("event_consumer_cycle_failed", error_type=type(exc).__name__)
                await asyncio.sleep(2)

    async def close(self) -> None:
        await self._redis.aclose()


async def run_event_consumer(redis_url: str, temporal_client: Client) -> None:
    consumer = RedisStreamConsumer(redis_url, temporal_client)
    try:
        await consumer.run()
    finally:
        await consumer.close()
