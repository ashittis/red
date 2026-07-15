"""FastAPI app for the RED war-room UI.

Thin read-mostly surface over Layers 1-4. All feature routes live under `/api/*` and require
a bearer token; only `/health` is open. CORS allows the Vite dev origin (the dev frontend also
proxies `/api` -> :8000, so CORS is a belt-and-braces backup).

Run from the repo root:  uvicorn backend.api.main:app --reload
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import scheduler
from .routers import (
    analytics, briefs, copilot, drafts, ingestion, leaders, news, pipeline, refresh,
    retrieval, social,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start the realtime auto-refresh loop (no-op unless realtime.enabled / env on).
    scheduler.start()
    yield
    await scheduler.stop()


app = FastAPI(title="RED War-Room API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["meta"])
def health() -> dict:
    """Open liveness probe — the only route that does not require a token."""
    return {"status": "ok"}


for r in (briefs, leaders, ingestion, pipeline, social, drafts, copilot, retrieval, news,
          analytics, refresh):
    app.include_router(r.router)
