"""Redis-backed atomic rate limiting for public ingestion."""

from uuid import UUID

from redis.asyncio import Redis

from acli.core.errors import ExternalServiceError, RateLimitError


async def check_ingestion_rate_limit(
    *, organization_id: UUID, key_id: UUID, limit: int, redis_url: str
) -> None:
    """Enforce a per-key fixed one-minute window using one atomic Redis script."""
    if limit < 1:
        raise ValueError("rate limit must be positive")
    redis = Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
    try:
        key = f"acli:ingestion:{organization_id}:{key_id}"
        count = await redis.eval(
            "local n = redis.call('INCR', KEYS[1]); "
            "if n == 1 then redis.call('EXPIRE', KEYS[1], 60) end; return n",
            1,
            key,
        )
        if int(count) > limit:
            raise RateLimitError(message="Ingestion rate limit exceeded")
    except RateLimitError:
        raise
    except Exception as exc:
        raise ExternalServiceError(
            message="Ingestion rate limiter is unavailable", status_code=503
        ) from exc
    finally:
        await redis.aclose()
