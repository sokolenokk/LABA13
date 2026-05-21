"""Smoke-тесты дашборда: главная и страница задачи рендерятся."""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import router as api_router
from app.dashboard.routes import router as dashboard_router
from app.llm_proxy import LLMProxy
from app.orchestrator import Orchestrator
from app.state import TaskRecord, TaskStore


class FakeNats:
    def __init__(self) -> None:
        self.published: list = []
        self.connected = True

    async def publish(self, subject, env):
        self.published.append((subject, env))

    async def subscribe(self, subject, handler, *, queue=None):
        pass


def _make_app():
    fake = FakeNats()
    store = TaskStore()
    app = FastAPI()
    app.include_router(api_router)
    app.include_router(dashboard_router)
    app.state.nats = fake
    app.state.store = store
    app.state.orchestrator = Orchestrator(nats=fake, store=store)  # type: ignore[arg-type]
    app.state.llm = LLMProxy(nats=fake)  # type: ignore[arg-type]
    return app, store


@pytest.fixture()
def client():
    app, store = _make_app()
    return TestClient(app), store


def test_index_renders_empty(client):
    tc, _ = client
    resp = tc.get("/")
    assert resp.status_code == 200
    assert "lab13" in resp.text
    assert "Новая бронь" in resp.text
    assert "пока пусто" in resp.text


@pytest.mark.asyncio
async def test_index_shows_task_row(client):
    tc, store = client
    await store.create(TaskRecord(
        order_id="abc12345-1111-2222-3333-444455556666",
        task_id="t-1",
        trace_id="",
        status="booking",
        payload={"hotel": "Hilton", "city": "Moscow", "check_in": "2026-06-01",
                 "check_out": "2026-06-05", "guests": 2},
    ))
    resp = tc.get("/")
    assert resp.status_code == 200
    assert "abc12345" in resp.text
    assert "Hilton" in resp.text
    # Статус выведен с CSS-классом
    assert 'status-booking' in resp.text


@pytest.mark.asyncio
async def test_task_detail_renders(client):
    tc, store = client
    await store.create(TaskRecord(
        order_id="o-detail",
        task_id="t-detail",
        trace_id="abc123",
        status="done",
        payload={"hotel": "Marriott", "check_in": "2026-06-01",
                 "check_out": "2026-06-05", "guests": 2},
        result={"booking_id": "b-1", "winner": "booking-2", "winner_cost": 3.5,
                "offers": [{"agent_id": "booking-1", "cost": 5.0},
                           {"agent_id": "booking-2", "cost": 3.5}]},
    ))
    resp = tc.get("/tasks/o-detail")
    assert resp.status_code == 200
    assert "o-detail" in resp.text
    assert "booking-2" in resp.text
    # Ссылка на Jaeger trace построена
    assert "16686/trace/abc123" in resp.text


def test_task_detail_404(client):
    tc, _ = client
    resp = tc.get("/tasks/nope")
    assert resp.status_code == 404
