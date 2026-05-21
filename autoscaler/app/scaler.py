"""Логика принятия решения о масштабировании.

Вход: число pending-задач из Redis (orch:tasks с активными статусами),
суммарная нагрузка booking-агентов (booking:agent:load:*), текущее число
running booking-контейнеров.

Выход: целевое число booking-агентов в пределах [min_replicas, max_replicas].

Правило простое и читаемое:
    pressure = pending + sum(loads)
    target   = ceil(pressure / per_agent_capacity), clamp to [min, max]

Hysteresis: если target отличается от current не больше чем на 1,
   решение принимаем; если резкий скачок — двигаемся на 1 шаг в сторону цели,
   чтобы не делать +5 разом.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScalingPolicy:
    min_replicas: int = 1
    max_replicas: int = 5
    per_agent_capacity: float = 2.0   # сколько активных задач «удобно» держать на одном агенте
    step: int = 1                      # за один тик меняем не более чем на step


@dataclass(frozen=True)
class Metrics:
    pending: int                       # задач в активных статусах
    total_load: int                    # сумма booking:agent:load:*
    current_replicas: int              # сколько сейчас запущено


def decide_target(metrics: Metrics, policy: ScalingPolicy) -> int:
    pressure = metrics.pending + metrics.total_load
    raw_target = math.ceil(pressure / max(policy.per_agent_capacity, 0.1))
    target = max(policy.min_replicas, min(policy.max_replicas, raw_target))

    delta = target - metrics.current_replicas
    if abs(delta) <= policy.step:
        return target
    # делаем шаг в нужную сторону
    direction = 1 if delta > 0 else -1
    return metrics.current_replicas + direction * policy.step
