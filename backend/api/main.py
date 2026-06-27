"""FastAPI app for the RED war-room UI.

Thin read-mostly surface over Layers 1-4. All feature routes live under `/api/*` and require
a bearer token; only `/health` is open. CORS allows the Vite dev origin (the dev frontend also
proxies `/api` -> :8000, so CORS is a belt-and-braces backup).

Run from the repo root:  uvicorn backend.api.main:app --reload
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import (
    analytics, briefs, copilot, drafts, ingestion, leaders, news, pipeline, retrieval,
    social,
)

app = FastAPI(title="RED War-Room API", version="0.1.0")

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
          analytics):
    app.include_router(r.router)
