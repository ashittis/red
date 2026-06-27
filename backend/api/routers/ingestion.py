"""Ingestion router — wraps Layer 1's ready-items load for the Live Feed screen.

Returns a deliberately minimal shape (not the full IngestedArticle) — the feed only needs
to show what came in and how DMK-relevant it scored.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from backend.layer1_ingestion import store as l1_store
from ..auth import require_token
from ..deps import ingestion_conn

router = APIRouter(prefix="/api/ingestion", tags=["ingestion"], dependencies=[Depends(require_token)])


@router.get("/items")
def list_items(
    since: Optional[str] = None,
    limit: Optional[int] = Query(default=None, ge=1),
    conn=Depends(ingestion_conn),
) -> list[dict]:
    items = l1_store.load_ready_items(conn, since=since)
    if limit is not None:
        items = items[:limit]
    return [
        {
            "id": a.id,
            "title": a.title,
            "source_name": a.source_name,
            "published_at": a.published_at,
            "dmk_relevance_score": a.dmk_relevance_score,
            "status": a.status,
        }
        for a in items
    ]
