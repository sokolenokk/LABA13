"""Лёгкая обёртка над nats-py для publish/subscribe конвертов Envelope."""
from __future__ import annotations

import logging
from typing import Awaitable, Callable

from nats.aio.client import Client as NATS
from nats.aio.msg import Msg

from .message import Envelope

log = logging.getLogger(__name__)

Handler = Callable[[Envelope, Msg], Awaitable[None]]


class NatsClient:
    def __init__(self, url: str) -> None:
        self._url = url
        self._nc = NATS()

    @property
    def connected(self) -> bool:
        return self._nc.is_connected

    async def connect(self) -> None:
        await self._nc.connect(
            servers=[self._url],
            name="orchestrator",
            max_reconnect_attempts=-1,
            reconnect_time_wait=1,
            allow_reconnect=True,
        )
        log.info("connected to NATS at %s", self._url)

    async def close(self) -> None:
        if self._nc.is_connected:
            await self._nc.drain()
            log.info("NATS connection drained")

    async def publish(self, subject: str, envelope: Envelope) -> None:
        await self._nc.publish(subject, envelope.to_bytes())
        log.debug("→ %s task=%s type=%s", subject, envelope.task_id, envelope.type)

    async def subscribe(self, subject: str, handler: Handler, *, queue: str | None = None) -> None:
        async def _wrapper(msg: Msg) -> None:
            try:
                env = Envelope.from_bytes(msg.data)
            except Exception:  # noqa: BLE001
                log.exception("failed to decode envelope on %s", subject)
                return
            try:
                await handler(env, msg)
            except Exception:  # noqa: BLE001
                log.exception("handler error on %s task=%s", subject, env.task_id)

        await self._nc.subscribe(subject, cb=_wrapper, queue=queue or "")
        log.info("subscribed to %s%s", subject, f" (queue={queue})" if queue else "")
