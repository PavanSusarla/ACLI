"""Operator commands for inspecting and replaying Redis dead-letter events."""

import argparse
import asyncio
import json
from typing import Any, cast

from redis.asyncio import Redis
from redis.exceptions import WatchError

from acli.core.config import get_settings
from acli.event_queue.redis_consumer import _DEAD_LETTER_STREAM, _STREAM
from acli.outbox.consumer import CommunicationEvent, InvalidQueueEvent, parse_communication_event

_MAX_LIST_COUNT = 500


class DeadLetterNotFound(Exception):
    """The requested dead-letter stream entry does not exist."""


class DeadLetterReplayNotConfirmed(Exception):
    """A replay was requested without explicit operator confirmation."""


class DeadLetterReplayConflict(Exception):
    """Another operator changed the selected entry during replay."""


def _original_fields(fields: dict[str, str]) -> tuple[dict[str, str], CommunicationEvent]:
    try:
        document: Any = json.loads(fields["fields"])
        if not isinstance(document, dict) or any(
            not isinstance(key, str) or not isinstance(value, str)
            for key, value in document.items()
        ):
            raise ValueError("stored stream fields must be a string mapping")
        event = parse_communication_event(document)
    except (KeyError, TypeError, ValueError, InvalidQueueEvent) as exc:
        raise InvalidQueueEvent("dead-letter entry does not contain a valid event") from exc

    if event.event_type != "communication.received":
        raise InvalidQueueEvent("only communication.received events can be replayed")
    return document, event


async def list_dead_letters(redis: Redis, *, count: int = 100) -> list[dict[str, str | None]]:
    """Return newest dead-letter metadata without exposing message contents."""
    if not 1 <= count <= _MAX_LIST_COUNT:
        raise ValueError(f"count must be between 1 and {_MAX_LIST_COUNT}")

    entries: Any = await redis.xrevrange(_DEAD_LETTER_STREAM, count=count)
    result: list[dict[str, str | None]] = []
    for entry_id, raw_fields in entries or []:
        if raw_fields is None:
            continue
        fields = {str(key): str(value) for key, value in raw_fields.items()}
        row: dict[str, str | None] = {
            "dead_letter_id": str(entry_id),
            "source_message_id": fields.get("source_message_id"),
            "error_type": fields.get("error_type"),
            "event_id": None,
            "organization_id": None,
            "event_type": None,
        }
        try:
            _, event = _original_fields(fields)
        except InvalidQueueEvent:
            pass
        else:
            row["event_id"] = str(event.event_id)
            row["organization_id"] = str(event.organization_id)
            row["event_type"] = event.event_type
        result.append(row)
    return result


async def replay_dead_letter(redis: Redis, dead_letter_id: str, *, confirmed: bool) -> str:
    """Atomically enqueue a validated event and remove its DLQ entry."""
    if not confirmed:
        raise DeadLetterReplayNotConfirmed("replay requires explicit confirmation")
    async with redis.pipeline(transaction=True) as pipeline:
        await pipeline.watch(_DEAD_LETTER_STREAM)
        entries: Any = await pipeline.xrange(
            _DEAD_LETTER_STREAM,
            min=dead_letter_id,
            max=dead_letter_id,
            count=1,
        )
        if not entries:
            raise DeadLetterNotFound(dead_letter_id)
        _, raw_fields = entries[0]
        if raw_fields is None:
            raise InvalidQueueEvent("dead-letter entry has no fields")
        stored_fields = {str(key): str(value) for key, value in raw_fields.items()}
        event_fields, _ = _original_fields(stored_fields)
        pipeline.multi()
        pipeline.xadd(_STREAM, cast(Any, event_fields))
        pipeline.xdel(_DEAD_LETTER_STREAM, dead_letter_id)
        try:
            result = await pipeline.execute()
        except WatchError as exc:
            raise DeadLetterReplayConflict(dead_letter_id) from exc
    stream_id = result[0]
    if not stream_id:
        raise RuntimeError("Redis did not return the replayed event stream ID")
    return str(stream_id)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    list_parser = subparsers.add_parser("list", help="list dead-letter metadata")
    list_parser.add_argument("--count", type=int, default=100)
    replay_parser = subparsers.add_parser("replay", help="requeue one valid event")
    replay_parser.add_argument("dead_letter_id")
    replay_parser.add_argument(
        "--confirm",
        action="store_true",
        help="confirm that the selected event should be reprocessed",
    )
    return parser


async def _run(args: argparse.Namespace) -> None:
    redis = Redis.from_url(
        get_settings().redis_url,
        socket_connect_timeout=2,
        socket_timeout=10,
        decode_responses=True,
    )
    try:
        if args.command == "list":
            rows = await list_dead_letters(redis, count=args.count)
            print(json.dumps(rows, indent=2))
            return
        stream_id = await replay_dead_letter(
            redis,
            args.dead_letter_id,
            confirmed=args.confirm,
        )
        print(json.dumps({"replayed_to_stream_id": stream_id}))
    finally:
        await redis.aclose()


def main() -> None:
    args = _parser().parse_args()
    try:
        asyncio.run(_run(args))
    except (
        DeadLetterNotFound,
        DeadLetterReplayConflict,
        DeadLetterReplayNotConfirmed,
        InvalidQueueEvent,
        ValueError,
    ) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
