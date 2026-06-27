"""Copilot router — the single entry point the side panel calls (POST /api/copilot/act).

The panel passes the Context Object untouched; the Orchestrator scopes the action to it
and (for mutating actions) creates a new Draft version via the Workflow Service. Like the
drafts router, this depends on `current_user` so the version's author and the audit event
are attributable. `GET /api/copilot/actions` lets the panel render available actions.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.layer5_copilot import orchestrator
from backend.layer5_copilot.schema import User
from ..auth import current_user
from ..deps import copilot_conn

router = APIRouter(prefix="/api/copilot", tags=["copilot"])

_ERROR_STATUS = {
    "unknown_action": 422,
    "missing_context": 422,
    "not_found": 404,
    "generation_failed": 502,
}


@router.get("/actions")
def list_actions(_user: User = Depends(current_user)) -> dict:
    return {"actions": orchestrator.available_actions()}


class ActRequest(BaseModel):
    action: str
    context: dict = Field(default_factory=dict)   # the Context Object (II.5)
    params: dict = Field(default_factory=dict)


@router.post("/act")
def act(
    req: ActRequest, conn=Depends(copilot_conn), user: User = Depends(current_user),
) -> dict:
    try:
        return orchestrator.act(conn, req.action, req.context, user, params=req.params)
    except orchestrator.OrchestratorError as e:
        raise HTTPException(status_code=_ERROR_STATUS.get(e.code, 400), detail=e.message)
