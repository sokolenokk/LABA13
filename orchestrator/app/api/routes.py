"""REST API оркестратора."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from ..llm_proxy import LLMProxy
from ..orchestrator import Orchestrator
from ..pipeline import Pipeline
from ..state import TaskStore

router = APIRouter(prefix="/api", tags=["api"])


class BookingRequest(BaseModel):
    hotel: str = ""
    city: str = ""
    check_in: str = Field(..., description="YYYY-MM-DD")
    check_out: str = Field(..., description="YYYY-MM-DD")
    guests: int = Field(1, ge=1, le=20)

    @field_validator("check_in", "check_out")
    @classmethod
    def _validate_date(cls, value: str) -> str:
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("invalid date, expected YYYY-MM-DD") from exc
        return value


def _orch(request: Request) -> Orchestrator:
    return request.app.state.orchestrator  # type: ignore[no-any-return]


def _store(request: Request) -> TaskStore:
    return request.app.state.store  # type: ignore[no-any-return]


def _pipeline(request: Request) -> Pipeline:
    return request.app.state.pipeline  # type: ignore[no-any-return]


def _llm(request: Request) -> LLMProxy:
    return request.app.state.llm  # type: ignore[no-any-return]


class LLMQuery(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


@router.post("/booking", status_code=202)
async def create_booking(body: BookingRequest, request: Request) -> dict:
    record = await _orch(request).start_booking(body.model_dump())
    return {"order_id": record.order_id, "status": record.status, "task_id": record.task_id}


@router.get("/tasks")
async def list_tasks(request: Request) -> dict:
    items = await _store(request).list()
    return {"items": [item.to_dict() for item in items], "count": len(items)}


@router.get("/tasks/{order_id}")
async def get_task(order_id: str, request: Request) -> dict:
    item = await _store(request).get(order_id)
    if item is None:
        raise HTTPException(status_code=404, detail="task not found")
    return item.to_dict()


@router.post("/tasks/{order_id}/cancel", status_code=202)
async def cancel_task(order_id: str, request: Request) -> dict:
    record = await _pipeline(request).request_cancellation(order_id)
    if record is None:
        raise HTTPException(status_code=404, detail="task not found or has no booking_id yet")
    return {"order_id": order_id, "status": "cancelling"}


@router.post("/llm/query", status_code=202)
async def llm_query(body: LLMQuery, request: Request) -> dict:
    task_id = await _llm(request).ask(body.question)
    return {"task_id": task_id, "status": "pending"}


@router.get("/llm/{task_id}")
async def llm_answer(task_id: str, request: Request) -> dict:
    answer = await _llm(request).get(task_id)
    if answer is None:
        raise HTTPException(status_code=404, detail="not ready or unknown task_id")
    return {"task_id": task_id, "answer": answer}
