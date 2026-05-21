"""Каноничный конверт сообщения NATS (см. CLAUDE.md §5).

Совместим с Go-агентами: внешний JSON содержит task_id, trace_id, type,
payload и metadata. Конверт сериализуется напрямую в JSON.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Metadata(BaseModel):
    timestamp: str = Field(default_factory=_utcnow_iso)
    retry_count: int = 0
    pipeline_step: int = 0
    source_agent: str = ""
    reply_to: str = ""


class Envelope(BaseModel):
    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    trace_id: str = ""
    type: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)
    metadata: Metadata = Field(default_factory=Metadata)

    def to_bytes(self) -> bytes:
        return json.dumps(self.model_dump(), ensure_ascii=False).encode("utf-8")

    @classmethod
    def from_bytes(cls, raw: bytes) -> "Envelope":
        data = json.loads(raw.decode("utf-8"))
        return cls.model_validate(data)


def new_envelope(
    msg_type: str,
    payload: dict[str, Any],
    *,
    task_id: str | None = None,
    trace_id: str = "",
    pipeline_step: int = 0,
) -> Envelope:
    """Удобный конструктор с автогенерацией task_id."""
    return Envelope(
        task_id=task_id or str(uuid.uuid4()),
        trace_id=trace_id,
        type=msg_type,
        payload=payload,
        metadata=Metadata(pipeline_step=pipeline_step),
    )
