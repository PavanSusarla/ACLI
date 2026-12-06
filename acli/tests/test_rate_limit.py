"""Unit tests for the public ingestion rate limiter."""

import asyncio
import uuid

import pytest
from redis.asyncio import Redis

from acli.core.errors import RateLimitError
from acli.rate_limit import check_ingestion_rate_limit


def test_ingestion_rate_limit_blocks_requests_over_limit(monkeypatch):
    class FakeRedis:
        count = 0

        async def eval(self, *_args):
            self.count += 1
            return self.count

        async def aclose(self):
            return None

    client = FakeRedis()
    monkeypatch.setattr(Redis, "from_url", lambda *_args, **_kwargs: client)
    params = {
        "organization_id": uuid.uuid4(),
        "key_id": uuid.uuid4(),
        "limit": 1,
        "redis_url": "redis://unused",
    }

    asyncio.run(check_ingestion_rate_limit(**params))
    with pytest.raises(RateLimitError):
        asyncio.run(check_ingestion_rate_limit(**params))
