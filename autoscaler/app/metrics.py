"""Сбор метрик: pending-задачи из orch:tasks и нагрузка booking-агентов."""
from __future__ import annotations

import json
import logging
from typing import Protocol

log = logging.getLogger(__name__)

ACTIVE_STATUSES = {"searching", "bidding", "booking", "paying", "cancelling"}


class AsyncRedis(Protocol):
    async def smembers(self, name: str) -> list[str] | set[str]: ...
    async def get(self, name: str) -> str | None: ...
    async def keys(self, pattern: str) -> list[str]: ...


async def count_pending(redis: AsyncRedis) -> int:
    """Сколько orch:task:* сейчас в активных статусах."""
    try:
        ids = await redis.smembers("orch:tasks")
    except Exception:  # noqa: BLE001
        log.exception("redis smembers orch:tasks failed")
        return 0
    count = 0
    for order_id in ids:
        raw = await redis.get(f"orch:task:{order_id}")
        if raw is None:
            continue
        try:
            d = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if d.get("status") in ACTIVE_STATUSES:
            count += 1
    return count


async def sum_agent_load(redis: AsyncRedis) -> int:
    """Сумма всех booking:agent:load:*. Каждый ключ — счётчик заказов на агенте."""
    try:
        keys = await redis.keys("booking:agent:load:*")
    except Exception:  # noqa: BLE001
        log.exception("redis keys failed")
        return 0
    total = 0
    for k in keys:
        v = await redis.get(k)
        if v is None:
            continue
        try:
            total += int(v)
        except (TypeError, ValueError):
            continue
    return total
