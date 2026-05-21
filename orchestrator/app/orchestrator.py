"""Основная логика оркестратора: приём заявки → старт pipeline."""
from __future__ import annotations

import logging
import uuid
from typing import Any

from . import subjects
from .message import new_envelope
from .nats_client import NatsClient
from .state import TaskRecord, TaskStore
from .tracing import tracer

log = logging.getLogger(__name__)


class Orchestrator:
    def __init__(self, nats: NatsClient, store: TaskStore) -> None:
        self.nats = nats
        self.store = store

    async def start_booking(self, request: dict[str, Any]) -> TaskRecord:
        """Регистрирует заявку и публикует первое сообщение pipeline (search)."""
        order_id = str(uuid.uuid4())
        with tracer().start_as_current_span(
            "orchestrator.start_booking",
            attributes={"order.id": order_id, "messaging.system": "nats"},
        ) as span:
            # Реальный OTel trace_id — Go-агенты получат его в Envelope.metadata
            # и продолжат span под общим родителем.
            ctx = span.get_span_context()
            trace_id = f"{ctx.trace_id:032x}" if ctx.is_valid else uuid.uuid4().hex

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
            span.set_attribute("task.id", envelope.task_id)
            span.set_attribute("envelope.trace_id", trace_id)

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
