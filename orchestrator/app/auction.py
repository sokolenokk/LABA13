"""Аукцион booking-агентов: сбор офферов в окне таймаута и выбор победителя.

Использование:
    auction.open(order_id)        # подготовить будущий слот для офферов
    publish(BOOKING_BID)
    offers = await auction.wait(order_id, window=1.5)
    winner = pick_winner(offers)
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Offer:
    agent_id: str
    order_id: str
    cost: float

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "Offer":
        return cls(
            agent_id=str(payload.get("agent_id", "")),
            order_id=str(payload.get("order_id", "")),
            cost=float(payload.get("cost", 0.0)),
        )


class AuctionBroker:
    """Состояние всех открытых аукционов: order_id → список собранных офферов."""

    def __init__(self) -> None:
        self._slots: dict[str, list[Offer]] = {}
        self._lock = asyncio.Lock()

    async def open(self, order_id: str) -> None:
        async with self._lock:
            self._slots[order_id] = []

    async def deposit(self, offer: Offer) -> bool:
        """Положить оффер в слот. Возвращает True, если слот открыт."""
        async with self._lock:
            slot = self._slots.get(offer.order_id)
            if slot is None:
                log.debug("late offer for closed auction order=%s agent=%s",
                          offer.order_id, offer.agent_id)
                return False
            slot.append(offer)
            return True

    async def close(self, order_id: str) -> list[Offer]:
        async with self._lock:
            return self._slots.pop(order_id, [])

    async def wait(self, order_id: str, window: float) -> list[Offer]:
        """Подождать `window` секунд и закрыть аукцион, вернув все офферы."""
        await asyncio.sleep(window)
        return await self.close(order_id)


def pick_winner(offers: list[Offer]) -> Offer | None:
    """Выбираем оффер с минимальным cost. При равенстве — первый по agent_id."""
    if not offers:
        return None
    return min(offers, key=lambda o: (o.cost, o.agent_id))
