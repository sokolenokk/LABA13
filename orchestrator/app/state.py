"""Хранилище статусов задач: in-memory словарь + опциональный Redis.

На шаге 5 Redis ещё не критичен — основной источник правды in-memory.
На шаге 7 сюда добавится дублирование в Redis.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

log = logging.getLogger(__name__)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class TaskRecord:
    order_id: str
    task_id: str
    trace_id: str
    status: str  # created | searching | bidding | booking | paying | done | failed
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


class TaskStore:
    """Потокобезопасное in-memory хранилище задач."""

    def __init__(self) -> None:
        self._items: dict[str, TaskRecord] = {}
        self._lock = asyncio.Lock()

    async def create(self, record: TaskRecord) -> TaskRecord:
        async with self._lock:
            self._items[record.order_id] = record
            log.info("task created order=%s status=%s", record.order_id, record.status)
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
            return item

    async def get(self, order_id: str) -> TaskRecord | None:
        async with self._lock:
            return self._items.get(order_id)

    async def list(self) -> list[TaskRecord]:
        async with self._lock:
            return list(self._items.values())
