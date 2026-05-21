"""LLM-агент: подписка на tasks.llm.query → ответ через LLMClient → tasks.llm.response."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import uuid
from datetime import datetime, timezone

from nats.aio.client import Client as NATS
from nats.aio.msg import Msg

from .llm_client import LLMClient, LLMConfig

log = logging.getLogger("llm-agent")

SUBJECT_QUERY = "tasks.llm.query"
SUBJECT_RESPONSE = "tasks.llm.response"


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class LLMAgent:
    def __init__(self, nc: NATS, client: LLMClient) -> None:
        self.nc = nc
        self.client = client

    async def start(self) -> None:
        await self.nc.subscribe(SUBJECT_QUERY, cb=self._on_query, queue="llm-workers")
        log.info("subscribed to %s", SUBJECT_QUERY)

    async def _on_query(self, msg: Msg) -> None:
        try:
            envelope = json.loads(msg.data.decode("utf-8"))
        except Exception:  # noqa: BLE001
            log.exception("bad envelope on %s", msg.subject)
            return

        payload = envelope.get("payload") or {}
        question = str(payload.get("question") or payload.get("text") or "").strip()
        task_id = envelope.get("task_id") or str(uuid.uuid4())
        trace_id = envelope.get("trace_id", "")

        log.info("query task=%s len=%d", task_id, len(question))
        try:
            answer = await self.client.ask(question)
        except Exception as exc:  # noqa: BLE001
            log.exception("LLM call failed")
            answer = {"answer": f"Извините, не удалось ответить ({exc})",
                      "model": "error", "source": "error"}

        out_envelope = {
            "task_id": task_id,
            "trace_id": trace_id,
            "type": "llm_response",
            "payload": {"question": question, **answer},
            "metadata": {
                "timestamp": _utcnow(),
                "retry_count": 0,
                "source_agent": "llm-agent",
            },
        }
        await self.nc.publish(
            SUBJECT_RESPONSE,
            json.dumps(out_envelope, ensure_ascii=False).encode("utf-8"),
        )


async def _run() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    nats_url = os.getenv("NATS_URL", "nats://nats:4222")
    nc = NATS()
    await nc.connect(servers=[nats_url], name="llm-agent",
                     max_reconnect_attempts=-1, reconnect_time_wait=1)
    log.info("connected to NATS at %s", nats_url)

    cfg = LLMConfig.from_env()
    log.info("LLM mode=%s model=%s", "api" if cfg.api_key else "mock", cfg.model)
    agent = LLMAgent(nc, LLMClient(cfg))
    await agent.start()

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    log.info("llm-agent ready")
    await stop.wait()
    log.info("llm-agent shutting down")
    await nc.drain()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
