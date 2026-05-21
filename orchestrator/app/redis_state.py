"""Зеркало TaskRecord в Redis — переживает рестарт оркестратора.

Ключи:
    orch:task:{order_id}    JSON-снимок TaskRecord
    orch:tasks               SET всех order_id (для восстановления при старте)
"""
from __future__ import annotations

import json
import logging
from typing import Any, Protocol

log = logging.getLogger(__name__)

TASK_PREFIX = "orch:task:"
TASK_INDEX = "orch:tasks"


class AsyncRedisLike(Protocol):
    """Минимальный интерфейс — совместим и с redis.asyncio.Redis, и с fakeredis."""

    async def set(self, name: str, value: str) -> Any: ...
    async def get(self, name: str) -> Any: ...
    async def sadd(self, name: str, *values: str) -> Any: ...
    async def smembers(self, name: str) -> Any: ...
    async def delete(self, *names: str) -> Any: ...
    async def srem(self, name: str, *values: str) -> Any: ...
    async def aclose(self) -> Any: ...


class RedisTaskMirror:
    """Тонкая обёртка над redis.asyncio.Redis для дублирования задач."""

    def __init__(self, client: AsyncRedisLike) -> None:
        self._r = client

    @classmethod
    def from_url(cls, url: str) -> "RedisTaskMirror":
        from redis.asyncio import Redis

        client = Redis.from_url(url, decode_responses=True)
        return cls(client)

    async def save(self, record_dict: dict[str, Any]) -> None:
        order_id = record_dict["order_id"]
        await self._r.set(TASK_PREFIX + order_id, json.dumps(record_dict, ensure_ascii=False))
        await self._r.sadd(TASK_INDEX, order_id)

    async def get(self, order_id: str) -> dict[str, Any] | None:
        raw = await self._r.get(TASK_PREFIX + order_id)
        if raw is None:
            return None
        return json.loads(raw)

    async def list_all(self) -> list[dict[str, Any]]:
        ids = await self._r.smembers(TASK_INDEX)
        if not ids:
            return []
        items: list[dict[str, Any]] = []
        for order_id in ids:
            data = await self.get(order_id)
            if data is not None:
                items.append(data)
        return items

    async def delete(self, order_id: str) -> None:
        await self._r.delete(TASK_PREFIX + order_id)
        await self._r.srem(TASK_INDEX, order_id)

    async def close(self) -> None:
        await self._r.aclose()
