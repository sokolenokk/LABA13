"""Тесты инициализации OTel и факта создания спанов в pipeline."""
from __future__ import annotations

from app.tracing import init_tracing, tracer


def test_init_tracing_without_endpoint_is_noop():
    shutdown = init_tracing("test", endpoint="")
    assert callable(shutdown)
    # Должен корректно завершиться без ошибки
    shutdown()


def test_tracer_returns_usable_object_even_without_init():
    # До init у нас глобальный NoOp provider — он тоже должен создавать span.
    with tracer("test").start_as_current_span("noop") as span:
        # Спан существует, атрибуты можно ставить без падения.
        span.set_attribute("key", "value")
