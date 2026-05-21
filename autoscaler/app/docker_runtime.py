"""Тонкая обёртка над Docker SDK для масштабирования booking-сервиса.

Работаем с *подобными compose* контейнерами через метки `com.docker.compose.*`,
которые расставляет docker compose. Поднимаем новый контейнер по образу
текущего booking-сервиса; гасим самый свежий.
"""
from __future__ import annotations

import logging
import os
from typing import Any

import docker
from docker.models.containers import Container

log = logging.getLogger(__name__)

COMPOSE_PROJECT_LABEL = "com.docker.compose.project"
COMPOSE_SERVICE_LABEL = "com.docker.compose.service"


class DockerRuntime:
    def __init__(self, project: str, service: str = "booking") -> None:
        self.project = project
        self.service = service
        self._client = docker.from_env()

    def list_booking_containers(self) -> list[Container]:
        flt = {
            "label": [
                f"{COMPOSE_PROJECT_LABEL}={self.project}",
                f"{COMPOSE_SERVICE_LABEL}={self.service}",
            ],
            "status": "running",
        }
        return self._client.containers.list(filters=flt)

    def current_count(self) -> int:
        return len(self.list_booking_containers())

    def scale_up(self, count: int = 1) -> list[str]:
        """Запустить `count` новых booking-контейнеров по образу существующих."""
        existing = self.list_booking_containers()
        if not existing:
            raise RuntimeError(
                "no booking containers running — нечего клонировать; "
                "запустите `docker compose up` хотя бы с одним booking-агентом"
            )
        template = existing[0]
        spec = self._spec_from(template)

        started = []
        for _ in range(count):
            c = self._client.containers.run(**spec)
            log.info("scale up: started %s (image=%s)", c.short_id, spec["image"])
            started.append(c.short_id)
        return started

    def scale_down(self, count: int = 1) -> list[str]:
        """Остановить и удалить `count` booking-контейнеров (самые свежие)."""
        existing = self.list_booking_containers()
        # сортируем по времени старта по убыванию — гасим самые молодые
        existing.sort(key=lambda c: c.attrs.get("State", {}).get("StartedAt", ""), reverse=True)
        stopped = []
        for c in existing[:count]:
            try:
                c.stop(timeout=10)
                c.remove(force=True)
                log.info("scale down: stopped %s", c.short_id)
                stopped.append(c.short_id)
            except Exception:  # noqa: BLE001
                log.exception("failed to stop %s", c.short_id)
        return stopped

    @staticmethod
    def _spec_from(c: Container) -> dict[str, Any]:
        """Собираем kwargs для containers.run(), повторяющие шаблон существующего."""
        cfg = c.attrs.get("Config", {})
        host = c.attrs.get("HostConfig", {}) or {}
        networks = c.attrs.get("NetworkSettings", {}).get("Networks", {}) or {}
        # любая сеть из compose — берём первую (у нас одна — lab13-net)
        network_name = next(iter(networks.keys()), None)

        # Помечаем метками compose-проекта, чтобы наш новый контейнер тоже
        # учитывался при list_booking_containers().
        labels = dict(cfg.get("Labels") or {})
        # com.docker.compose.container-number, чтобы compose не запутался —
        # ставим высокий, чтоб не пересекаться с теми, что вёл сам compose.
        existing_num = labels.get("com.docker.compose.container-number", "1")
        try:
            labels["com.docker.compose.container-number"] = str(int(existing_num) + 1000)
        except ValueError:
            labels["com.docker.compose.container-number"] = "1001"

        return {
            "image": cfg.get("Image"),
            "environment": cfg.get("Env") or [],
            "labels": labels,
            "network": network_name,
            "detach": True,
            "remove": False,
        }


def detect_project_name() -> str:
    """Compose кладёт имя проекта в env-переменную или мы выводим из image-имени."""
    return os.getenv("COMPOSE_PROJECT_NAME", "lab13")
