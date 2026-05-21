"""Прокси для LLM-агента: POST /api/llm/query → NATS, GET /api/llm/{task_id} → ответ.

Оркестратор подписывается на tasks.llm.response и складывает ответы в словарь.
Pipeline для брони он не трогает — это отдельный канал «вопрос-ответ».
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from nats.aio.msg import Msg

from . import subjects
from .message import Envelope, new_envelope
from .nats_client import NatsClient

log = logging.getLogger(__name__)


class LLMProxy:
    def __init__(self, nats: NatsClient) -> None:
        self.nats = nats
        self._answers: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        await self.nats.subscribe(subjects.LLM_RESPONSE, self._on_response)

    async def ask(self, question: str) -> str:
        """Публикует вопрос. Возвращает task_id для последующего опроса."""
        task_id = str(uuid.uuid4())
        env = new_envelope(
            "llm_query",
            {"question": question},
            task_id=task_id,
        )
        await self.nats.publish(subjects.LLM_QUERY, env)
        log.info("llm query task=%s len=%d", task_id, len(question))
        return task_id

    async def get(self, task_id: str) -> dict[str, Any] | None:
        async with self._lock:
            return self._answers.get(task_id)

    async def _on_response(self, env: Envelope, _msg: Msg) -> None:
        async with self._lock:
            self._answers[env.task_id] = env.payload
        log.info("llm response task=%s source=%s",
                 env.task_id, env.payload.get("source"))
