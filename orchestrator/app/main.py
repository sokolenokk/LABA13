"""FastAPI entry point оркестратора лаб. №13."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from .api.routes import router as api_router
from .config import settings
from .dashboard.routes import router as dashboard_router
from .llm_proxy import LLMProxy
from .nats_client import NatsClient
from .orchestrator import Orchestrator
from .pipeline import Pipeline
from .redis_state import RedisTaskMirror
from .state import TaskStore
from .tracing import init_tracing


def _setup_logging() -> None:
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    _setup_logging()
    log = logging.getLogger("orchestrator.lifespan")

    otel_shutdown = init_tracing(settings.service_name)
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        FastAPIInstrumentor.instrument_app(app)
    except Exception:  # noqa: BLE001
        log.exception("FastAPI instrumentation failed (продолжаем без неё)")

    nats = NatsClient(settings.nats_url)
    await nats.connect()

    mirror: RedisTaskMirror | None
    try:
        mirror = RedisTaskMirror.from_url(settings.redis_url)
        # ping через get несуществующего ключа — проверяет соединение
        await mirror.get("__ping__")
        log.info("connected to Redis at %s", settings.redis_url)
    except Exception:  # noqa: BLE001
        log.exception("Redis unavailable — продолжаем без зеркала")
        mirror = None

    store = TaskStore(mirror=mirror)
    await store.warmup()
    orchestrator = Orchestrator(nats=nats, store=store)
    pipeline = Pipeline(nats=nats, store=store, settings=settings)
    await pipeline.start()
    llm = LLMProxy(nats=nats)
    await llm.start()

    app.state.nats = nats
    app.state.redis = mirror
    app.state.store = store
    app.state.orchestrator = orchestrator
    app.state.pipeline = pipeline
    app.state.llm = llm

    log.info("orchestrator ready nats=%s redis=%s",
             settings.nats_url, "on" if mirror else "off")
    try:
        yield
    finally:
        await nats.close()
        if mirror is not None:
            await mirror.close()
        try:
            otel_shutdown()
        except Exception:  # noqa: BLE001
            log.exception("otel shutdown error")
        log.info("orchestrator stopped")


app = FastAPI(title="lab13 orchestrator", lifespan=lifespan)
app.include_router(api_router)
app.include_router(dashboard_router)


@app.get("/health")
async def health() -> dict[str, object]:
    nats = getattr(app.state, "nats", None)
    redis = getattr(app.state, "redis", None)
    return {
        "status": "ok",
        "nats_connected": bool(nats and nats.connected),
        "redis_connected": redis is not None,
    }
