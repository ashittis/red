"""Refresh router — status + manual trigger for the auto-refresh scheduler.

The UI polls GET /api/refresh/status to show "updated Xs ago" / a live indicator, and
POST /api/refresh/now fires an immediate cycle (non-blocking — it returns at once and the
UI sees the result via the next status poll).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.layer5_copilot.schema import User
from .. import scheduler
from ..auth import current_user

router = APIRouter(prefix="/api/refresh", tags=["refresh"])


@router.get("/status")
def refresh_status(_user: User = Depends(current_user)) -> dict:
    return scheduler.status()


@router.post("/now")
def refresh_now(_user: User = Depends(current_user)) -> dict:
    """Kick off a refresh cycle in the background. 'triggered' is false if one is already
    running (the in-flight cycle continues)."""
    triggered = scheduler.trigger()
    return {"triggered": triggered, **scheduler.status()}
