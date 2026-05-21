"""Stub entrypoint — full implementation in step 5."""
from fastapi import FastAPI

app = FastAPI(title="lab13 orchestrator (stub)")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
