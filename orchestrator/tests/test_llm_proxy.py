"""Тесты LLMProxy (REST → NATS query, и сбор response из NATS)."""
from __future__ import annotations

import pytest

from app.llm_proxy import LLMProxy
from app.message import Envelope, new_envelope


class FakeNats:
    def __init__(self) -> None:
        self.published: list[tuple[str, Envelope]] = []
        self.subscribed: list[str] = []
        self.connected = True

    async def publish(self, subject, env):
        self.published.append((subject, env))

    async def subscribe(self, subject, handler, *, queue=None):
        self.subscribed.append(subject)


@pytest.mark.asyncio
async def test_ask_publishes_query():
    fake = FakeNats()
    proxy = LLMProxy(nats=fake)  # type: ignore[arg-type]
    await proxy.start()
    assert "tasks.llm.response" in fake.subscribed

    task_id = await proxy.ask("Подскажи отель в Сочи на двоих")
    assert task_id
    assert len(fake.published) == 1
    subj, env = fake.published[0]
    assert subj == "tasks.llm.query"
    assert env.payload["question"].startswith("Подскажи")
    assert env.task_id == task_id


@pytest.mark.asyncio
async def test_get_returns_none_until_response_arrives():
    fake = FakeNats()
    proxy = LLMProxy(nats=fake)  # type: ignore[arg-type]
    assert await proxy.get("missing") is None

    env = new_envelope(
        "llm_response",
        {"answer": "Рекомендую Hilton Sochi", "model": "test", "source": "mock"},
        task_id="t-42",
    )
    await proxy._on_response(env, None)  # type: ignore[arg-type]
    got = await proxy.get("t-42")
    assert got["answer"] == "Рекомендую Hilton Sochi"
    assert got["source"] == "mock"
