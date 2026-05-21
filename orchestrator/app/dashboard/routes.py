"""Jinja2-страницы дашборда."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from ..state import TaskStore

_TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))

router = APIRouter(tags=["dashboard"])


def _store(request: Request) -> TaskStore:
    return request.app.state.store  # type: ignore[no-any-return]


@router.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    items = await _store(request).list()
    # Свежие сверху
    items_sorted = sorted(items, key=lambda r: r.updated_at, reverse=True)
    return templates.TemplateResponse(
        request, "index.html", {"tasks": items_sorted, "task_count": len(items_sorted)},
    )


@router.get("/tasks/{order_id}", response_class=HTMLResponse)
async def task_detail(order_id: str, request: Request) -> HTMLResponse:
    item = await _store(request).get(order_id)
    if item is None:
        raise HTTPException(status_code=404, detail="task not found")
    return templates.TemplateResponse(request, "task.html", {"task": item})
