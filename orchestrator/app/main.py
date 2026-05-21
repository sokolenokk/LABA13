"""FastAPI entry point оркестратора лаб. №13."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from .api.routes import router as api_router
from .config import settings
from .nats_client import NatsClient
from .orchestrator import Orchestrator
from .pipeline import Pipeline
from .state import TaskStore


def _setup_logging() -> None:
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    _setup_logging()
    log = logging.getLogger("orchestrator.lifespan")

    nats = NatsClient(settings.nats_url)
    await nats.connect()

    store = TaskStore()
    orchestrator = Orchestrator(nats=nats, store=store)
    pipeline = Pipeline(nats=nats, store=store, settings=settings)
    await pipeline.start()

    app.state.nats = nats
    app.state.store = store
    app.state.orchestrator = orchestrator
    app.state.pipeline = pipeline

    log.info("orchestrator ready, nats=%s", settings.nats_url)
    try:
        yield
    finally:
        await nats.close()
        log.info("orchestrator stopped")


app = FastAPI(title="lab13 orchestrator", lifespan=lifespan)
app.include_router(api_router)


@app.get("/health")
async def health() -> dict[str, object]:
    nats = getattr(app.state, "nats", None)
    return {
        "status": "ok",
        "nats_connected": bool(nats and nats.connected),
    }
