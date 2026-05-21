"""End-to-end сценарий: search → bid → offer → assign → booking → payment.

Эмулируем все ответы Go-агентов через FakeNats и прогоняем задачу до status=done.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace

import pytest

from app.config import load_settings
from app.message import new_envelope
from app.orchestrator import Orchestrator
from app.pipeline import Pipeline
from app.state import TaskStore


class FakeNats:
    def __init__(self) -> None:
        self.published: list = []
        self.connected = True

    async def publish(self, subject, env):
        self.published.append((subject, env))

    async def subscribe(self, subject, handler, *, queue=None):
        pass


def _fast():
    return replace(load_settings(), auction_window=0.05)


@pytest.mark.asyncio
async def test_full_happy_path():
    fake = FakeNats()
    store = TaskStore()
    orch = Orchestrator(nats=fake, store=store)  # type: ignore[arg-type]
    pipe = Pipeline(nats=fake, store=store, settings=_fast())  # type: ignore[arg-type]
    await pipe.start()

    # 1) клиент инициирует бронь
    rec = await orch.start_booking({
        "hotel": "Hilton", "city": "Moscow",
        "check_in": "2026-06-01", "check_out": "2026-06-05", "guests": 2,
    })
    order_id = rec.order_id

    # 2) эмулируем ответ room_search
    search_env = new_envelope(
        "search_result",
        {"order_id": order_id, "rooms": [
            {"hotel": "Hilton", "city": "Moscow", "rating": 4.6, "room_id": "101",
             "capacity": 2, "price": 8500},
            {"hotel": "Marriott", "city": "Moscow", "rating": 4.7, "room_id": "301",
             "capacity": 2, "price": 9200},
        ]},
        task_id=rec.task_id,
        trace_id=rec.trace_id,
    )
    await pipe._on_search_result(search_env, None)  # type: ignore[arg-type]
    await asyncio.sleep(0.01)
    # должен полететь bid
    bids = [m for m in fake.published if m[0] == "tasks.booking.bid"]
    assert len(bids) == 1
    assert bids[0][1].payload["room"]["hotel"] == "Marriott"

    # 3) два booking-агента бьются за заказ
    await pipe._on_booking_offer(
        new_envelope("booking_offer", {"agent_id": "booking-A", "order_id": order_id, "cost": 9.0}),
        None,  # type: ignore[arg-type]
    )
    await pipe._on_booking_offer(
        new_envelope("booking_offer", {"agent_id": "booking-B", "order_id": order_id, "cost": 4.2}),
        None,  # type: ignore[arg-type]
    )
    await asyncio.sleep(0.1)
    # assign ушёл победителю
    assigns = [m for m in fake.published if m[0] == "tasks.booking.assign"]
    assert len(assigns) == 1
    assert assigns[0][1].payload["agent_id"] == "booking-B"

    # 4) booking-агент подтвердил бронь
    await pipe._on_booking_result(
        new_envelope("booking_result", {
            "order_id": order_id, "agent_id": "booking-B",
            "booking_id": "bk-1", "status": "booked", "amount": 9200,
        }),
        None,  # type: ignore[arg-type]
    )
    rec2 = await store.get(order_id)
    assert rec2.status == "paying"

    # 5) payment вернул успех
    await pipe._on_payment_result(
        new_envelope("payment_result", {
            "order_id": order_id, "booking_id": "bk-1",
            "status": "paid", "txn_id": "tx-1",
        }),
        None,  # type: ignore[arg-type]
    )
    rec3 = await store.get(order_id)
    assert rec3.status == "done"
    assert rec3.result["txn_id"] == "tx-1"
    assert rec3.result["winner"] == "booking-B"

    # 6) сценарий отмены поверх готовой брони
    await pipe.request_cancellation(order_id)
    cancels = [m for m in fake.published if m[0] == "tasks.cancellation"]
    assert len(cancels) == 1
    assert cancels[0][1].payload["booking_id"] == "bk-1"

    await pipe._on_cancellation_result(
        new_envelope("cancellation_result", {
            "order_id": order_id, "booking_id": "bk-1",
            "status": "cancelled", "refund": 9200,
        }),
        None,  # type: ignore[arg-type]
    )
    rec4 = await store.get(order_id)
    assert rec4.status == "cancelled"
    assert rec4.result["refund"] == 9200

    # 7) история переходов содержит весь путь
    sts = [h["to"] for h in rec4.history]
    assert sts[:5] == ["bidding", "booking", "paying", "done", "cancelling"]
    assert sts[-1] == "cancelled"
