"""Настройки оркестратора, читаются из переменных окружения."""
from __future__ import annotations

import os
from dataclasses import dataclass


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return value if value not in (None, "") else default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw in (None, ""):
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    nats_url: str
    redis_url: str
    log_level: str
    service_name: str
    # таймауты pipeline-шагов (секунды)
    search_timeout: float
    auction_window: float
    booking_timeout: float
    payment_timeout: float


def load_settings() -> Settings:
    return Settings(
        nats_url=_env("NATS_URL", "nats://nats:4222"),
        redis_url=_env("REDIS_URL", "redis://redis:6379/0"),
        log_level=_env("LOG_LEVEL", "INFO").upper(),
        service_name=_env("OTEL_SERVICE_NAME", "orchestrator"),
        search_timeout=_env_float("SEARCH_TIMEOUT", 5.0),
        auction_window=_env_float("AUCTION_WINDOW", 1.5),
        booking_timeout=_env_float("BOOKING_TIMEOUT", 5.0),
        payment_timeout=_env_float("PAYMENT_TIMEOUT", 5.0),
    )


settings = load_settings()
