"""Хранилище статусов задач: in-memory словарь + опциональное Redis-зеркало.

Шаг 7: TaskStore теперь принимает RedisTaskMirror и после каждого изменения
дублирует TaskRecord в Redis. При старте оркестратор зовёт `warmup()` —
тёплая загрузка задач из Redis (переживание рестарта).
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from .redis_state import RedisTaskMirror

log = logging.getLogger(__name__)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class TaskRecord:
    order_id: str
    task_id: str
    trace_id: str
    status: str  # created | searching | bidding | booking | paying | done | failed | cancelling | cancelled
    payload: dict[str, Any]
    history: list[dict[str, Any]] = field(default_factory=list)
    result: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_utcnow_iso)
    updated_at: str = field(default_factory=_utcnow_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "order_id": self.order_id,
            "task_id": self.task_id,
            "trace_id": self.trace_id,
            "status": self.status,
            "payload": self.payload,
            "history": self.history,
            "result": self.result,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskRecord":
        return cls(
            order_id=data["order_id"],
            task_id=data["task_id"],
            trace_id=data.get("trace_id", ""),
            status=data["status"],
            payload=data.get("payload", {}),
            history=data.get("history", []),
            result=data.get("result", {}),
            created_at=data.get("created_at", _utcnow_iso()),
            updated_at=data.get("updated_at", _utcnow_iso()),
        )


class TaskStore:
    """Async-safe in-memory хранилище задач с опциональным зеркалом в Redis."""

    def __init__(self, mirror: "RedisTaskMirror | None" = None) -> None:
        self._items: dict[str, TaskRecord] = {}
        self._lock = asyncio.Lock()
        self._mirror = mirror

    async def warmup(self) -> int:
        """Поднять задачи из Redis (вызывается на старте). Возвращает количество."""
        if self._mirror is None:
            return 0
        try:
            items = await self._mirror.list_all()
        except Exception:  # noqa: BLE001
            log.exception("redis warmup failed — продолжаем с пустым store")
            return 0
        async with self._lock:
            for data in items:
                rec = TaskRecord.from_dict(data)
                self._items[rec.order_id] = rec
        log.info("warmup: loaded %d tasks from redis", len(items))
        return len(items)

    async def _mirror_save(self, record: TaskRecord) -> None:
        if self._mirror is None:
            return
        try:
            await self._mirror.save(record.to_dict())
        except Exception:  # noqa: BLE001
            log.exception("redis mirror save failed order=%s", record.order_id)

    async def create(self, record: TaskRecord) -> TaskRecord:
        async with self._lock:
            self._items[record.order_id] = record
            log.info("task created order=%s status=%s", record.order_id, record.status)
        await self._mirror_save(record)
        return record

    async def update(self, order_id: str, *, status: str | None = None, **fields: Any) -> TaskRecord | None:
        async with self._lock:
            item = self._items.get(order_id)
            if item is None:
                return None
            if status is not None and status != item.status:
                item.history.append({"at": _utcnow_iso(), "from": item.status, "to": status})
                item.status = status
            for key, value in fields.items():
                if hasattr(item, key):
                    setattr(item, key, value)
                else:
                    item.result[key] = value
            item.updated_at = _utcnow_iso()
            snapshot = item
        await self._mirror_save(snapshot)
        return snapshot

    async def get(self, order_id: str) -> TaskRecord | None:
        async with self._lock:
            return self._items.get(order_id)

    async def list(self) -> list[TaskRecord]:
        async with self._lock:
            return list(self._items.values())
