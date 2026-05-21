"""Инициализация OpenTelemetry с OTLP-экспортером в Jaeger.

Если OTEL_EXPORTER_OTLP_ENDPOINT пустой — возвращаем no-op shutdown,
оркестратор продолжит работать без трассировки (например, в CI/unit-тестах).
"""
from __future__ import annotations

import logging
import os
from typing import Awaitable, Callable

from opentelemetry import propagate, trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.propagators.composite import CompositePropagator
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from opentelemetry.baggage.propagation import W3CBaggagePropagator

log = logging.getLogger(__name__)

_ShutdownFn = Callable[[], Awaitable[None] | None]


def init_tracing(service_name: str, endpoint: str | None = None) -> _ShutdownFn:
    """Поднимает глобальный TracerProvider. Возвращает shutdown-функцию."""
    endpoint = endpoint or os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "")
    if not endpoint:
        log.info("OTel disabled (no OTEL_EXPORTER_OTLP_ENDPOINT)")
        return lambda: None

    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=_strip_http(endpoint), insecure=True)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    propagate.set_global_textmap(CompositePropagator([
        TraceContextTextMapPropagator(),
        W3CBaggagePropagator(),
    ]))
    log.info("OTel initialized service=%s endpoint=%s", service_name, endpoint)

    def shutdown() -> None:
        provider.shutdown()

    return shutdown


def tracer(name: str = "lab13.orchestrator"):
    return trace.get_tracer(name)


def _strip_http(s: str) -> str:
    for prefix in ("http://", "https://", "grpc://"):
        if s.startswith(prefix):
            return s[len(prefix):]
    return s
