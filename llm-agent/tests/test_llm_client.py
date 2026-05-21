"""Тесты LLMClient: mock-режим без ключа и API-режим с мок-httpx."""
from __future__ import annotations

import httpx
import pytest

from app.llm_client import LLMClient, LLMConfig


def _cfg(api_key: str = "") -> LLMConfig:
    return LLMConfig(api_key=api_key, base_url="https://example.com/v1",
                     model="test/model", timeout=5.0)


@pytest.mark.asyncio
async def test_mock_mode_without_key():
    client = LLMClient(_cfg(api_key=""))
    res = await client.ask("Какой у вас лучший отель в Москве?")
    assert res["source"] == "mock"
    assert res["model"] == "mock"
    assert "Москве" in res["answer"] or "поездки" in res["answer"]


@pytest.mark.asyncio
async def test_mock_mode_empty_question():
    client = LLMClient(_cfg(api_key=""))
    res = await client.ask("")
    assert res["source"] == "mock"
    assert "Здравствуйте" in res["answer"]


@pytest.mark.asyncio
async def test_api_mode_uses_httpx():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization", "")
        import json as _json
        captured["body"] = _json.loads(request.read().decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": "Здравствуйте! Рекомендую Hilton Moscow."}}
                ],
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http:
        client = LLMClient(_cfg(api_key="sk-test"), http_client=http)
        res = await client.ask("Что выбрать в Москве?")

    assert res["source"] == "api"
    assert res["model"] == "test/model"
    assert "Hilton" in res["answer"]
    assert captured["url"].endswith("/chat/completions")
    assert captured["auth"] == "Bearer sk-test"
    assert captured["body"]["model"] == "test/model"
    messages = captured["body"]["messages"]
    assert messages[1]["role"] == "user"
    assert "Что выбрать" in messages[1]["content"]


@pytest.mark.asyncio
async def test_api_mode_propagates_http_error():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http:
        client = LLMClient(_cfg(api_key="sk-test"), http_client=http)
        with pytest.raises(httpx.HTTPStatusError):
            await client.ask("hello")
