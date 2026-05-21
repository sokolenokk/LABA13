"""HTTP-клиент к OpenAI-совместимому API (OpenRouter / DeepSeek).

Если OPENROUTER_API_KEY пустой, клиент работает в mock-режиме: возвращает
шаблонный ответ без обращения к сети. Это удобно для CI и для запуска
системы без ключа.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass

import httpx

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMConfig:
    api_key: str
    base_url: str
    model: str
    timeout: float

    @classmethod
    def from_env(cls) -> "LLMConfig":
        return cls(
            api_key=os.getenv("OPENROUTER_API_KEY", "").strip(),
            base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/"),
            model=os.getenv("OPENROUTER_MODEL", "deepseek/deepseek-chat"),
            timeout=float(os.getenv("LLM_TIMEOUT", "30")),
        )


SYSTEM_PROMPT = (
    "Ты — вежливый цифровой консьерж сети отелей. "
    "Помогай гостям выбрать гостиницу, объясняй услуги, отвечай кратко "
    "и по существу. Если вопрос вне темы — мягко вернись к гостиничной тематике."
)


class LLMClient:
    def __init__(self, cfg: LLMConfig, http_client: httpx.AsyncClient | None = None) -> None:
        self.cfg = cfg
        self._http = http_client

    async def ask(self, question: str, *, system: str = SYSTEM_PROMPT) -> dict:
        """Возвращает {answer, model, source} — source=mock|api."""
        if not self.cfg.api_key:
            return {
                "answer": self._mock_answer(question),
                "model": "mock",
                "source": "mock",
            }

        client = self._http or httpx.AsyncClient(timeout=self.cfg.timeout)
        owns_client = self._http is None
        try:
            resp = await client.post(
                f"{self.cfg.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.cfg.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.cfg.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": question},
                    ],
                    "temperature": 0.4,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            return {"answer": content.strip(), "model": self.cfg.model, "source": "api"}
        finally:
            if owns_client:
                await client.aclose()

    @staticmethod
    def _mock_answer(question: str) -> str:
        q = question.strip()
        if not q:
            return "Здравствуйте! Расскажите, что бы вы хотели узнать о наших отелях."
        return (
            "Спасибо за вопрос! Без подключённого LLM-провайдера я отвечаю шаблонно: "
            f"«{q[:120]}» — хороший выбор для поездки. Уточните даты и количество гостей, "
            "и я помогу подобрать номер."
        )
