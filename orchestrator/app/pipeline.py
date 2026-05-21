"""Pipeline-движок оркестратора.

Подписки на result-сабжекты и логика переходов задачи по статусам:
    searching → bidding → booking → paying → done / failed

На шаге 6 — прямой `tasks.booking.assign` после первого search-результата
(без аукциона). Шаг 8 заменит assign на bid + сбор offers.
Шаг 9 добавит сюда OpenTelemetry-span'ы.
"""
from __future__ import annotations

import logging
from typing import Any

from nats.aio.msg import Msg

from . import subjects
from .config import Settings
from .message import Envelope, new_envelope
from .nats_client import NatsClient
from .state import TaskRecord, TaskStore

log = logging.getLogger(__name__)


class Pipeline:
    def __init__(self, nats: NatsClient, store: TaskStore, settings: Settings) -> None:
        self.nats = nats
        self.store = store
        self.settings = settings

    async def start(self) -> None:
        """Подписаться на все result-сабжекты. Вызывается из lifespan."""
        await self.nats.subscribe(subjects.SEARCH_RESULT, self._on_search_result)
        await self.nats.subscribe(subjects.BOOKING_RESULT, self._on_booking_result)
        await self.nats.subscribe(subjects.PAYMENT_RESULT, self._on_payment_result)
        await self.nats.subscribe(subjects.CANCELLATION_RESULT, self._on_cancellation_result)
        log.info("pipeline subscriptions ready")

    # ---------- handlers ----------

    async def _on_search_result(self, env: Envelope, _msg: Msg) -> None:
        order_id = env.payload.get("order_id", "")
        rooms = env.payload.get("rooms") or []
        record = await self.store.get(order_id)
        if record is None:
            log.warning("search_result for unknown order=%s", order_id)
            return

        if not rooms:
            await self.store.update(order_id, status="failed", reason="no_rooms")
            log.info("pipeline: no rooms for order=%s", order_id)
            return

        chosen = self._choose_room(rooms)
        await self.store.update(
            order_id,
            status="booking",
            rooms=rooms,
            chosen_room=chosen,
        )

        # Шаг 6: прямой assign (без аукциона). Шаг 8 заменит на bid.
        assign_payload: dict[str, Any] = {
            "agent_id": "",  # пустой = любой свободный booking-worker
            "order_id": order_id,
            "room": chosen,
            "check_in": record.payload["check_in"],
            "check_out": record.payload["check_out"],
            "guests": record.payload["guests"],
        }
        assign_env = new_envelope(
            "booking_assign",
            assign_payload,
            task_id=env.task_id,
            trace_id=env.trace_id,
            pipeline_step=env.metadata.pipeline_step + 1,
        )
        await self.nats.publish(subjects.BOOKING_ASSIGN, assign_env)
        log.info("pipeline: search→booking order=%s room=%s", order_id, chosen.get("room_id"))

    async def _on_booking_result(self, env: Envelope, _msg: Msg) -> None:
        order_id = env.payload.get("order_id", "")
        status = env.payload.get("status", "")
        record = await self.store.get(order_id)
        if record is None:
            return

        if status == "booked":
            await self.store.update(
                order_id,
                status="paying",
                booking_id=env.payload.get("booking_id", ""),
                amount=env.payload.get("amount", 0),
                booking_agent=env.payload.get("agent_id", ""),
            )
            log.info(
                "pipeline: booking→paying order=%s booking=%s",
                order_id, env.payload.get("booking_id"),
            )
            # Сам payment-запрос публикует booking-агент (см. agents/internal/role/booking.go).
        else:
            await self.store.update(
                order_id,
                status="failed",
                reason=env.payload.get("reason", "booking_rejected"),
            )
            log.info("pipeline: booking failed order=%s reason=%s",
                     order_id, env.payload.get("reason"))

    async def _on_payment_result(self, env: Envelope, _msg: Msg) -> None:
        order_id = env.payload.get("order_id", "")
        status = env.payload.get("status", "")
        record = await self.store.get(order_id)
        if record is None:
            return

        if status == "paid":
            await self.store.update(
                order_id,
                status="done",
                txn_id=env.payload.get("txn_id", ""),
            )
            log.info("pipeline: paid order=%s txn=%s", order_id, env.payload.get("txn_id"))
        else:
            await self.store.update(
                order_id,
                status="failed",
                reason=env.payload.get("reason", "payment_failed"),
            )
            log.info("pipeline: payment failed order=%s reason=%s",
                     order_id, env.payload.get("reason"))

    async def _on_cancellation_result(self, env: Envelope, _msg: Msg) -> None:
        order_id = env.payload.get("order_id", "")
        status = env.payload.get("status", "")
        await self.store.update(
            order_id,
            status="cancelled" if status == "cancelled" else "failed",
            refund=env.payload.get("refund", 0),
        )
        log.info("pipeline: cancellation order=%s status=%s", order_id, status)

    # ---------- helpers ----------

    @staticmethod
    def _choose_room(rooms: list[dict[str, Any]]) -> dict[str, Any]:
        """Шаг 6: берём комнату с наибольшим рейтингом отеля, при равенстве — дешевле.

        На шаге 8 решение «какую комнату» останется здесь, а кому из booking-агентов
        её отдать — определит аукцион.
        """
        return sorted(
            rooms,
            key=lambda r: (-float(r.get("rating", 0)), int(r.get("price", 0))),
        )[0]

    async def request_cancellation(self, order_id: str) -> TaskRecord | None:
        """Отправить запрос на отмену существующей брони."""
        record = await self.store.get(order_id)
        if record is None or not record.result.get("booking_id"):
            return None

        payload = {
            "order_id": order_id,
            "booking_id": record.result["booking_id"],
        }
        env = new_envelope(
            "cancellation",
            payload,
            task_id=record.task_id,
            trace_id=record.trace_id,
        )
        await self.nats.publish(subjects.CANCELLATION_REQUEST, env)
        await self.store.update(order_id, status="cancelling")
        return record
