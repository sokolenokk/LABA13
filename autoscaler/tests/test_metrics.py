"""Тесты сбора метрик из Redis (fakeredis)."""
from __future__ import annotations

import json

import pytest
import pytest_asyncio
from fakeredis import aioredis as fakeaioredis

from app.metrics import count_pending, sum_agent_load


@pytest_asyncio.fixture()
async def redis():
    r = fakeaioredis.FakeRedis(decode_responses=True)
    yield r
    await r.aclose()


@pytest.mark.asyncio
async def test_count_pending_filters_active(redis):
    await redis.sadd("orch:tasks", "o-1", "o-2", "o-3", "o-4")
    await redis.set("orch:task:o-1", json.dumps({"status": "searching"}))
    await redis.set("orch:task:o-2", json.dumps({"status": "booking"}))
    await redis.set("orch:task:o-3", json.dumps({"status": "done"}))
    await redis.set("orch:task:o-4", json.dumps({"status": "failed"}))

    assert await count_pending(redis) == 2


@pytest.mark.asyncio
async def test_count_pending_handles_missing(redis):
    await redis.sadd("orch:tasks", "o-1")
    # самой записи нет
    assert await count_pending(redis) == 0


@pytest.mark.asyncio
async def test_count_pending_empty_set(redis):
    assert await count_pending(redis) == 0


@pytest.mark.asyncio
async def test_sum_agent_load(redis):
    await redis.set("booking:agent:load:a", "3")
    await redis.set("booking:agent:load:b", "7")
    await redis.set("booking:agent:load:c", "0")
    # посторонний ключ — не учитывается
    await redis.set("agent:other", "100")

    assert await sum_agent_load(redis) == 10


@pytest.mark.asyncio
async def test_sum_agent_load_handles_garbage(redis):
    await redis.set("booking:agent:load:a", "5")
    await redis.set("booking:agent:load:b", "not-a-number")
    assert await sum_agent_load(redis) == 5
