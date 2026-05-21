"""Основная логика оркестратора: приём заявки → старт pipeline."""
from __future__ import annotations

import logging
import uuid
from typing import Any

from . import subjects
from .message import new_envelope
from .nats_client import NatsClient
from .state import TaskRecord, TaskStore

log = logging.getLogger(__name__)


class Orchestrator:
    def __init__(self, nats: NatsClient, store: TaskStore) -> None:
        self.nats = nats
        self.store = store

    async def start_booking(self, request: dict[str, Any]) -> TaskRecord:
        """Регистрирует заявку и публикует первое сообщение pipeline (search)."""
        order_id = str(uuid.uuid4())
        trace_id = uuid.uuid4().hex  # placeholder, шаг 9 заменит на реальный otel trace_id

        payload = {
            "order_id": order_id,
            "hotel": request.get("hotel", ""),
            "city": request.get("city", ""),
            "check_in": request["check_in"],
            "check_out": request["check_out"],
            "guests": int(request.get("guests", 1)),
        }

        envelope = new_envelope(
            "search",
            payload,
            trace_id=trace_id,
            pipeline_step=1,
        )

        record = TaskRecord(
            order_id=order_id,
            task_id=envelope.task_id,
            trace_id=trace_id,
            status="searching",
            payload=payload,
        )
        await self.store.create(record)
        await self.nats.publish(subjects.SEARCH_REQUEST, envelope)
        log.info("pipeline started order=%s task=%s", order_id, envelope.task_id)
        return record
