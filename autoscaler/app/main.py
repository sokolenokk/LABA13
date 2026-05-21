"""Autoscaler: фоновый цикл — каждые N секунд читает метрики и применяет решение."""
from __future__ import annotations

import asyncio
import logging
import os
import signal
from redis.asyncio import Redis

from .docker_runtime import DockerRuntime, detect_project_name
from .metrics import count_pending, sum_agent_load
from .scaler import Metrics, ScalingPolicy, decide_target

log = logging.getLogger("autoscaler")


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


async def _tick(redis: Redis, runtime: DockerRuntime, policy: ScalingPolicy) -> None:
    pending = await count_pending(redis)
    load = await sum_agent_load(redis)
    current = runtime.current_count()
    metrics = Metrics(pending=pending, total_load=load, current_replicas=current)
    target = decide_target(metrics, policy)

    log.info(
        "tick pending=%d load=%d current=%d target=%d",
        pending, load, current, target,
    )

    if target == current:
        return
    delta = target - current
    try:
        if delta > 0:
            runtime.scale_up(delta)
        else:
            runtime.scale_down(-delta)
    except Exception:  # noqa: BLE001
        log.exception("scaling action failed (target=%d, current=%d)", target, current)


async def _run() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
    interval = _env_float("AUTOSCALE_INTERVAL", 5.0)
    policy = ScalingPolicy(
        min_replicas=_env_int("AUTOSCALE_MIN", 1),
        max_replicas=_env_int("AUTOSCALE_MAX", 5),
        per_agent_capacity=_env_float("AUTOSCALE_PER_AGENT", 2.0),
        step=_env_int("AUTOSCALE_STEP", 1),
    )
    project = detect_project_name()
    service = os.getenv("AUTOSCALE_SERVICE", "booking")

    redis = Redis.from_url(redis_url, decode_responses=True)
    runtime = DockerRuntime(project=project, service=service)

    log.info(
        "autoscaler ready project=%s service=%s policy=%s interval=%.1fs",
        project, service, policy, interval,
    )

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    while not stop.is_set():
        try:
            await _tick(redis, runtime, policy)
        except Exception:  # noqa: BLE001
            log.exception("tick failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass

    log.info("autoscaler shutting down")
    await redis.aclose()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
