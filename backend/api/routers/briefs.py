"""Briefs router — wraps Layer 2 (narrative) store + pipeline.

The brief shape returned is exactly `NarrativeBrief.to_dict()` — note `status` (top-level,
validated|flagged) is distinct from the nested `ideology.verdict` (aligned|partially_aligned|
misaligned). The frontend binds its status badge to `status` and its confidence bar to
`ideology.confidence`.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.layer2_narrative import pipeline as l2_pipeline
from backend.layer2_narrative import store as l2_store
from ..auth import require_token
from ..deps import briefs_conn
from ..run_lock import guard

router = APIRouter(prefix="/api/briefs", tags=["briefs"], dependencies=[Depends(require_token)])


@router.get("")
def list_briefs(
    status: Optional[str] = None,
    topic: Optional[str] = None,
    limit: Optional[int] = Query(default=None, ge=1),
    conn=Depends(briefs_conn),
) -> list[dict]:
    briefs = l2_store.load_briefs(conn, topic=topic, status=status)
    if limit is not None:
        briefs = briefs[:limit]
    return [b.to_dict() for b in briefs]


@router.get("/{brief_id}")
def get_brief(brief_id: str, conn=Depends(briefs_conn)) -> dict:
    brief = l2_store.get(conn, brief_id)
    if brief is None:
        raise HTTPException(status_code=404, detail=f"no brief with id {brief_id!r}")
    return brief.to_dict()


@router.post("/run")
def run_briefs() -> dict:
    """Wraps Layer 2's pipeline.run(). 409 if a briefs run is already in progress."""
    with guard("briefs"):
        return l2_pipeline.run()
