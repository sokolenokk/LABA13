"""Тесты LLMAgent на FakeNats."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.llm_client import LLMClient, LLMConfig
from app.main import LLMAgent, SUBJECT_RESPONSE


class FakeNats:
    def __init__(self) -> None:
        self.published: list[tuple[str, bytes]] = []
        self.subscribed: list[tuple[str, str]] = []

    async def publish(self, subject: str, data: bytes) -> None:
        self.published.append((subject, data))

    async def subscribe(self, subject: str, *, cb, queue: str = "") -> None:
        self.subscribed.append((subject, queue))
        # cb сохраняем сами не вызываем — будем дёргать handler напрямую


def _msg(envelope: dict) -> SimpleNamespace:
    return SimpleNamespace(
        subject="tasks.llm.query",
        data=json.dumps(envelope, ensure_ascii=False).encode("utf-8"),
    )


@pytest.mark.asyncio
async def test_agent_processes_query_in_mock_mode():
    fake = FakeNats()
    cfg = LLMConfig(api_key="", base_url="x", model="m", timeout=1.0)
    agent = LLMAgent(fake, LLMClient(cfg))  # type: ignore[arg-type]

    await agent.start()
    assert fake.subscribed == [("tasks.llm.query", "llm-workers")]

    envelope_in = {
        "task_id": "t-1",
        "trace_id": "trace-1",
        "type": "llm_query",
        "payload": {"question": "Что выбрать в Питере?"},
        "metadata": {"timestamp": "x", "retry_count": 0},
    }
    await agent._on_query(_msg(envelope_in))

    assert len(fake.published) == 1
    subject, raw = fake.published[0]
    assert subject == SUBJECT_RESPONSE
    out = json.loads(raw.decode("utf-8"))
    assert out["task_id"] == "t-1"
    assert out["trace_id"] == "trace-1"
    assert out["type"] == "llm_response"
    assert out["payload"]["source"] == "mock"
    assert out["payload"]["question"] == "Что выбрать в Питере?"
    assert out["metadata"]["source_agent"] == "llm-agent"


@pytest.mark.asyncio
async def test_agent_handles_broken_json():
    fake = FakeNats()
    cfg = LLMConfig(api_key="", base_url="x", model="m", timeout=1.0)
    agent = LLMAgent(fake, LLMClient(cfg))  # type: ignore[arg-type]

    bad = SimpleNamespace(subject="tasks.llm.query", data=b"not json")
    await agent._on_query(bad)
    # Никаких publish при ошибке декода
    assert fake.published == []


@pytest.mark.asyncio
async def test_agent_returns_error_envelope_on_llm_failure():
    fake = FakeNats()

    class BrokenClient:
        async def ask(self, _q: str) -> dict:
            raise RuntimeError("network down")

    agent = LLMAgent(fake, BrokenClient())  # type: ignore[arg-type]
    envelope_in = {"task_id": "t-2", "payload": {"question": "?"}}
    await agent._on_query(_msg(envelope_in))

    assert len(fake.published) == 1
    out = json.loads(fake.published[0][1].decode())
    assert out["payload"]["source"] == "error"
    assert "network down" in out["payload"]["answer"]
