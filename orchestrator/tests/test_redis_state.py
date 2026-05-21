"""Тесты Redis-зеркала и тёплой загрузки TaskStore."""
from __future__ import annotations

import pytest
import pytest_asyncio
from fakeredis import aioredis as fakeaioredis

from app.redis_state import RedisTaskMirror
from app.state import TaskRecord, TaskStore


@pytest_asyncio.fixture()
async def mirror():
    client = fakeaioredis.FakeRedis(decode_responses=True)
    m = RedisTaskMirror(client)
    yield m
    await m.close()


@pytest.fixture()
def sample_record():
    return TaskRecord(
        order_id="o-7",
        task_id="t-7",
        trace_id="trace-7",
        status="searching",
        payload={"hotel": "Hilton", "check_in": "2026-06-01",
                 "check_out": "2026-06-05", "guests": 2},
    )


@pytest.mark.asyncio
async def test_create_mirrors_to_redis(mirror, sample_record):
    store = TaskStore(mirror=mirror)
    await store.create(sample_record)
    data = await mirror.get("o-7")
    assert data is not None
    assert data["status"] == "searching"
    assert data["payload"]["hotel"] == "Hilton"


@pytest.mark.asyncio
async def test_update_mirrors_status_and_extras(mirror, sample_record):
    store = TaskStore(mirror=mirror)
    await store.create(sample_record)
    await store.update("o-7", status="booking", chosen_room={"room_id": "r-1"})
    await store.update("o-7", status="paying", booking_id="b-42", amount=4500)

    data = await mirror.get("o-7")
    assert data["status"] == "paying"
    # chosen_room и booking_id попали в result (т.к. нет таких атрибутов у TaskRecord)
    assert data["result"]["booking_id"] == "b-42"
    assert data["result"]["amount"] == 4500
    assert data["result"]["chosen_room"]["room_id"] == "r-1"
    # история переходов содержит оба шага
    transitions = [(h["from"], h["to"]) for h in data["history"]]
    assert ("searching", "booking") in transitions
    assert ("booking", "paying") in transitions


@pytest.mark.asyncio
async def test_warmup_restores_tasks(mirror, sample_record):
    """Имитируем «рестарт оркестратора»: сохранили задачу одним store,
    создали новый store с тем же mirror — warmup поднимает её обратно."""
    first = TaskStore(mirror=mirror)
    await first.create(sample_record)
    await first.update("o-7", status="done", txn_id="tx-9")

    second = TaskStore(mirror=mirror)
    restored = await second.warmup()
    assert restored == 1
    rec = await second.get("o-7")
    assert rec is not None
    assert rec.status == "done"
    assert rec.result["txn_id"] == "tx-9"
    assert rec.payload["hotel"] == "Hilton"


@pytest.mark.asyncio
async def test_warmup_empty_when_no_data(mirror):
    store = TaskStore(mirror=mirror)
    assert await store.warmup() == 0
    assert await store.list() == []


@pytest.mark.asyncio
async def test_store_works_without_mirror():
    """Графdegradation: если Redis недоступен, store работает в режиме in-memory."""
    store = TaskStore(mirror=None)
    rec = TaskRecord(order_id="x", task_id="t", trace_id="", status="searching", payload={})
    await store.create(rec)
    await store.update("x", status="done")
    fetched = await store.get("x")
    assert fetched.status == "done"
    assert await store.warmup() == 0
