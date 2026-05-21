"""Smoke-тесты REST API оркестратора (NATS замокан)."""
from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import router as api_router
from app.message import Envelope
from app.orchestrator import Orchestrator
from app.state import TaskStore


class FakeNats:
    def __init__(self) -> None:
        self.published: list[tuple[str, Envelope]] = []
        self.connected = True

    async def publish(self, subject: str, envelope: Envelope) -> None:
        self.published.append((subject, envelope))

    async def close(self) -> None:
        self.connected = False


def _make_app() -> tuple[FastAPI, FakeNats, TaskStore]:
    """Собираем приложение БЕЗ lifespan, чтобы не подключаться к живому NATS."""
    fake = FakeNats()
    store = TaskStore()
    app = FastAPI(title="lab13-orchestrator-test")
    app.include_router(api_router)
    app.state.nats = fake
    app.state.store = store
    app.state.orchestrator = Orchestrator(nats=fake, store=store)  # type: ignore[arg-type]
    return app, fake, store


@pytest.fixture()
def client() -> Any:
    app, fake, _ = _make_app()
    with TestClient(app) as tc:
        yield tc, fake


def test_create_booking_publishes_search(client: Any) -> None:
    tc, fake = client
    resp = tc.post(
        "/api/booking",
        json={"hotel": "Hilton", "check_in": "2026-06-01", "check_out": "2026-06-05", "guests": 2},
    )
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["status"] == "searching"
    assert body["order_id"]

    assert len(fake.published) == 1
    subject, env = fake.published[0]
    assert subject == "tasks.search"
    assert env.type == "search"
    assert env.payload["hotel"] == "Hilton"
    assert env.payload["check_in"] == "2026-06-01"
    assert env.payload["guests"] == 2


def test_get_task_returns_record(client: Any) -> None:
    tc, _ = client
    created = tc.post(
        "/api/booking",
        json={"check_in": "2026-06-01", "check_out": "2026-06-05", "guests": 1},
    ).json()
    order_id = created["order_id"]

    listed = tc.get("/api/tasks").json()
    assert listed["count"] >= 1
    assert any(item["order_id"] == order_id for item in listed["items"])

    one = tc.get(f"/api/tasks/{order_id}").json()
    assert one["order_id"] == order_id
    assert one["status"] == "searching"


def test_invalid_date_rejected(client: Any) -> None:
    tc, _ = client
    resp = tc.post(
        "/api/booking",
        json={"check_in": "not-a-date", "check_out": "2026-06-05", "guests": 1},
    )
    assert resp.status_code == 422
