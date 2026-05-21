"""Pipeline-движок оркестратора.

Подписки на result-сабжекты и логика переходов задачи по статусам:
    searching → bidding → booking → paying → done / failed

Шаг 8: между search.result и booking.assign выполняется аукцион:
    search.result → publish tasks.booking.bid → wait auction_window →
    pick offer with min cost → publish tasks.booking.assign(agent_id=winner)

Шаг 9 добавит сюда OpenTelemetry-span'ы.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from nats.aio.msg import Msg

from . import subjects
from .auction import AuctionBroker, Offer, pick_winner
from .config import Settings
from .message import Envelope, new_envelope
from .nats_client import NatsClient
from .state import TaskRecord, TaskStore
from .tracing import tracer

log = logging.getLogger(__name__)


class Pipeline:
    def __init__(self, nats: NatsClient, store: TaskStore, settings: Settings) -> None:
        self.nats = nats
        self.store = store
        self.settings = settings
        self.auction = AuctionBroker()

    async def start(self) -> None:
        """Подписаться на все result-сабжекты. Вызывается из lifespan."""
        await self.nats.subscribe(subjects.SEARCH_RESULT, self._on_search_result)
        await self.nats.subscribe(subjects.BOOKING_OFFER, self._on_booking_offer)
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
            status="bidding",
            rooms=rooms,
            chosen_room=chosen,
        )

        # Запускаем аукцион в фоне, чтобы не блокировать NATS-callback.
        asyncio.create_task(self._run_auction(env, record, chosen))

    async def _run_auction(self, search_env: Envelope, record: TaskRecord, chosen: dict[str, Any]) -> None:
        order_id = record.order_id
        with tracer().start_as_current_span(
            "pipeline.auction",
            attributes={
                "order.id": order_id,
                "task.id": search_env.task_id,
                "auction.window_s": self.settings.auction_window,
                "room.hotel": chosen.get("hotel", ""),
                "room.id": chosen.get("room_id", ""),
            },
        ) as span:
            await self.auction.open(order_id)

            bid_payload: dict[str, Any] = {
                "order_id": order_id,
                "room": chosen,
                "check_in": record.payload["check_in"],
                "check_out": record.payload["check_out"],
                "guests": record.payload["guests"],
            }
            bid_env = new_envelope(
                "booking_bid",
                bid_payload,
                task_id=search_env.task_id,
                trace_id=search_env.trace_id,
                pipeline_step=search_env.metadata.pipeline_step + 1,
            )
            await self.nats.publish(subjects.BOOKING_BID, bid_env)
            log.info("auction: open order=%s window=%.2fs", order_id, self.settings.auction_window)

            offers = await self.auction.wait(order_id, self.settings.auction_window)
            winner = pick_winner(offers)
            span.set_attribute("auction.offers_count", len(offers))

            await self.store.update(
                order_id,
                offers=[{"agent_id": o.agent_id, "cost": o.cost} for o in offers],
            )

            if winner is None:
                await self.store.update(order_id, status="failed", reason="no_bidders")
                span.set_attribute("auction.winner", "")
                log.info("auction: no bidders order=%s", order_id)
                return

            await self.store.update(order_id, status="booking", winner=winner.agent_id, winner_cost=winner.cost)
            span.set_attribute("auction.winner", winner.agent_id)
            span.set_attribute("auction.winner_cost", winner.cost)
            log.info(
                "auction: winner order=%s agent=%s cost=%.3f offers=%d",
                order_id, winner.agent_id, winner.cost, len(offers),
            )

            assign_payload: dict[str, Any] = {
                "agent_id": winner.agent_id,
                "order_id": order_id,
                "room": chosen,
                "check_in": record.payload["check_in"],
                "check_out": record.payload["check_out"],
                "guests": record.payload["guests"],
            }
            assign_env = new_envelope(
                "booking_assign",
                assign_payload,
                task_id=search_env.task_id,
                trace_id=search_env.trace_id,
                pipeline_step=search_env.metadata.pipeline_step + 2,
            )
            await self.nats.publish(subjects.BOOKING_ASSIGN, assign_env)

    async def _on_booking_offer(self, env: Envelope, _msg: Msg) -> None:
        offer = Offer.from_payload(env.payload)
        accepted = await self.auction.deposit(offer)
        if accepted:
            log.debug("offer in: order=%s agent=%s cost=%.3f",
                      offer.order_id, offer.agent_id, offer.cost)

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
        """Берём комнату с наибольшим рейтингом отеля, при равенстве — дешевле."""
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
