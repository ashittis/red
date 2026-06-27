"""Analytics router — the PRD I.8 success metrics over the review workflow (Phase 6)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.layer5_copilot import analytics
from backend.layer5_copilot.schema import User
from ..auth import current_user
from ..deps import copilot_conn

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("")
def get_analytics(conn=Depends(copilot_conn), _user: User = Depends(current_user)) -> dict:
    return analytics.compute(conn)
