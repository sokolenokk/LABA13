"""Тесты pipeline-движка оркестратора."""
from __future__ import annotations

import pytest

from app.config import load_settings
from app.message import Envelope, new_envelope
from app.pipeline import Pipeline
from app.state import TaskRecord, TaskStore


class FakeNats:
    def __init__(self) -> None:
        self.published: list[tuple[str, Envelope]] = []
        self.subscribed: list[tuple[str, object]] = []
        self.connected = True

    async def publish(self, subject, envelope):
        self.published.append((subject, envelope))

    async def subscribe(self, subject, handler, *, queue=None):
        self.subscribed.append((subject, handler))


@pytest.fixture()
async def env_pipeline():
    fake = FakeNats()
    store = TaskStore()
    pipe = Pipeline(nats=fake, store=store, settings=load_settings())  # type: ignore[arg-type]
    record = await store.create(
        TaskRecord(
            order_id="o-1",
            task_id="t-1",
            trace_id="trace-1",
            status="searching",
            payload={
                "order_id": "o-1",
                "hotel": "Hilton",
                "city": "Moscow",
                "check_in": "2026-06-01",
                "check_out": "2026-06-05",
                "guests": 2,
            },
        )
    )
    return pipe, fake, store, record


@pytest.mark.asyncio
async def test_subscribe_registers_all_result_subjects():
    fake = FakeNats()
    store = TaskStore()
    pipe = Pipeline(nats=fake, store=store, settings=load_settings())  # type: ignore[arg-type]
    await pipe.start()
    subs = {s for s, _ in fake.subscribed}
    assert subs == {
        "tasks.search.result",
        "tasks.booking.result",
        "tasks.payment.result",
        "tasks.cancellation.result",
    }


@pytest.mark.asyncio
async def test_search_result_triggers_booking_assign(env_pipeline):
    pipe, fake, store, _ = await env_pipeline
    env = new_envelope(
        "search_result",
        {
            "order_id": "o-1",
            "rooms": [
                {"hotel": "Hilton", "city": "Moscow", "rating": 4.6, "room_id": "h1-r1",
                 "capacity": 2, "price": 5000},
                {"hotel": "Marriott", "city": "Moscow", "rating": 4.8, "room_id": "m1-r1",
                 "capacity": 2, "price": 7000},
            ],
        },
        task_id="t-1",
        trace_id="trace-1",
    )
    await pipe._on_search_result(env, None)  # type: ignore[arg-type]

    assert len(fake.published) == 1
    subject, out = fake.published[0]
    assert subject == "tasks.booking.assign"
    assert out.payload["order_id"] == "o-1"
    # Выбрали Marriott (рейтинг выше)
    assert out.payload["room"]["hotel"] == "Marriott"
    rec = await store.get("o-1")
    assert rec is not None and rec.status == "booking"


@pytest.mark.asyncio
async def test_search_result_no_rooms_marks_failed(env_pipeline):
    pipe, fake, store, _ = await env_pipeline
    env = new_envelope("search_result", {"order_id": "o-1", "rooms": []})
    await pipe._on_search_result(env, None)  # type: ignore[arg-type]
    assert fake.published == []
    rec = await store.get("o-1")
    assert rec.status == "failed"
    assert rec.result["reason"] == "no_rooms"


@pytest.mark.asyncio
async def test_booking_result_booked_moves_to_paying(env_pipeline):
    pipe, fake, store, _ = await env_pipeline
    await store.update("o-1", status="booking")
    env = new_envelope(
        "booking_result",
        {
            "order_id": "o-1",
            "agent_id": "booking-1",
            "booking_id": "b-42",
            "status": "booked",
            "amount": 5000,
        },
    )
    await pipe._on_booking_result(env, None)  # type: ignore[arg-type]
    # Pipeline сам payment не публикует — это делает booking-агент в Go.
    assert fake.published == []
    rec = await store.get("o-1")
    assert rec.status == "paying"
    assert rec.result["booking_id"] == "b-42"
    assert rec.result["amount"] == 5000


@pytest.mark.asyncio
async def test_booking_result_rejected_marks_failed(env_pipeline):
    pipe, fake, store, _ = await env_pipeline
    env = new_envelope(
        "booking_result",
        {"order_id": "o-1", "status": "rejected", "reason": "room_taken"},
    )
    await pipe._on_booking_result(env, None)  # type: ignore[arg-type]
    rec = await store.get("o-1")
    assert rec.status == "failed"
    assert rec.result["reason"] == "room_taken"


@pytest.mark.asyncio
async def test_payment_result_paid_completes(env_pipeline):
    pipe, fake, store, _ = await env_pipeline
    env = new_envelope(
        "payment_result",
        {"order_id": "o-1", "booking_id": "b-42", "status": "paid", "txn_id": "tx-1"},
    )
    await pipe._on_payment_result(env, None)  # type: ignore[arg-type]
    rec = await store.get("o-1")
    assert rec.status == "done"
    assert rec.result["txn_id"] == "tx-1"


@pytest.mark.asyncio
async def test_payment_result_failed_marks_failed(env_pipeline):
    pipe, fake, store, _ = await env_pipeline
    env = new_envelope(
        "payment_result",
        {"order_id": "o-1", "booking_id": "b-42", "status": "failed", "reason": "card_declined"},
    )
    await pipe._on_payment_result(env, None)  # type: ignore[arg-type]
    rec = await store.get("o-1")
    assert rec.status == "failed"
    assert rec.result["reason"] == "card_declined"


@pytest.mark.asyncio
async def test_request_cancellation_publishes(env_pipeline):
    pipe, fake, store, _ = await env_pipeline
    await store.update("o-1", status="done", booking_id="b-42")
    rec = await pipe.request_cancellation("o-1")
    assert rec is not None
    assert len(fake.published) == 1
    subject, env = fake.published[0]
    assert subject == "tasks.cancellation"
    assert env.payload == {"order_id": "o-1", "booking_id": "b-42"}
    after = await store.get("o-1")
    assert after.status == "cancelling"


@pytest.mark.asyncio
async def test_request_cancellation_without_booking_returns_none(env_pipeline):
    pipe, fake, store, _ = await env_pipeline
    rec = await pipe.request_cancellation("o-1")  # booking_id ещё нет
    assert rec is None
    assert fake.published == []
