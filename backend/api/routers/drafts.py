"""Drafts router — the Layer 5 review workflow surface.

Read: list head drafts (newest version per lineage), fetch one draft with its full
version chain + audit trail. Write: move a draft through the review state machine via
`POST /api/drafts/{id}/transition`. Unlike the other routers (which depend on
`require_token`), these depend on `current_user` so the actor and role are known —
Approve/Reject are gated to approver/admin inside the Workflow Service (PRD I.6).

State is never written here; the router calls `workflow.transition`, which is the only
writer of draft state and the emitter of the immutable audit event.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.layer5_copilot import orchestrator
from backend.layer5_copilot import store as l5_store
from backend.layer5_copilot import workflow
from backend.layer5_copilot.schema import STATES, User
from ..auth import current_user
from ..deps import copilot_conn

router = APIRouter(prefix="/api/drafts", tags=["drafts"])

# WorkflowError / OrchestratorError code -> HTTP status.
_ERROR_STATUS = {
    "not_found": 404,
    "illegal_transition": 409,
    "forbidden": 403,
    "reason_required": 422,
    "unresolved_citations": 409,
    "generation_failed": 502,
    "brief_not_approved": 409,
}


class GenerateRequest(BaseModel):
    leader_id: str
    topic: str


@router.post("/generate")
def generate_draft(
    req: GenerateRequest, conn=Depends(copilot_conn), user: User = Depends(current_user),
) -> dict:
    """Generate a new draft from scratch via the pipeline (research -> outline -> draft ->
    guardrail). The new draft enters the review machine in `Generated` with its citations
    already resolved/flagged."""
    try:
        return orchestrator.generate(conn, req.leader_id, req.topic, user)
    except orchestrator.OrchestratorError as e:
        raise HTTPException(status_code=_ERROR_STATUS.get(e.code, 400), detail=e.message)


@router.post("/research")
def generate_research(
    req: GenerateRequest, conn=Depends(copilot_conn), user: User = Depends(current_user),
) -> dict:
    """Generate a deep-research brief (type='research_brief') — a reviewable, sourced
    artifact that must be approved before a Parliament draft can be made from it."""
    try:
        return orchestrator.generate_research(conn, req.leader_id, req.topic, user)
    except orchestrator.OrchestratorError as e:
        raise HTTPException(status_code=_ERROR_STATUS.get(e.code, 400), detail=e.message)


class ParliamentRequest(BaseModel):
    projection_id: str | None = None


@router.post("/{brief_id}/parliament")
def generate_parliament(
    brief_id: str, req: ParliamentRequest | None = None,
    conn=Depends(copilot_conn), user: User = Depends(current_user),
) -> dict:
    """Generate a Parliament-ready speech FROM an approved research brief (R-IS-3). 409 if
    the brief isn't approved yet (the fact-check gate, R-GR-4)."""
    projection = None
    if req and req.projection_id:
        projection = l5_store.get_projection(conn, req.projection_id)
    try:
        return orchestrator.generate_parliament(conn, brief_id, user, projection=projection)
    except orchestrator.OrchestratorError as e:
        raise HTTPException(status_code=_ERROR_STATUS.get(e.code, 400), detail=e.message)


@router.get("")
def list_drafts(
    leader_id: str | None = None, state: str | None = None,
    conn=Depends(copilot_conn), _user: User = Depends(current_user),
) -> list[dict]:
    """Head version of each lineage, optionally filtered by leader and/or state."""
    if state and state not in STATES:
        raise HTTPException(status_code=422, detail=f"unknown state {state!r}")
    return [d.to_dict() for d in l5_store.head_drafts(conn, leader_id=leader_id, state=state)]


@router.get("/{draft_id}")
def get_draft(
    draft_id: str, conn=Depends(copilot_conn), _user: User = Depends(current_user),
) -> dict:
    """One draft with its version chain, claim-level citations, and the exportable
    audit trail across the whole lineage (R-GR-5)."""
    d = l5_store.get_draft(conn, draft_id)
    if d is None:
        raise HTTPException(status_code=404, detail=f"no draft {draft_id!r}")
    return {
        **d.to_dict(),
        "versions": [v.to_dict() for v in l5_store.lineage(conn, d.root_id)],
        "citations": [c.to_dict() for c in l5_store.citations_for(conn, draft_id)],
        "audit_trail": [e.to_dict() for e in l5_store.audit_trail_for_root(conn, d.root_id)],
    }


class TransitionRequest(BaseModel):
    to_state: str
    reason: str | None = None


@router.post("/{draft_id}/transition")
def transition_draft(
    draft_id: str, req: TransitionRequest,
    conn=Depends(copilot_conn), user: User = Depends(current_user),
) -> dict:
    """Move a draft to a new state as the authenticated user. The Workflow Service
    enforces the transition table, RBAC, the reason requirement, and the provenance
    invariant; illegal requests map to 4xx."""
    try:
        d = workflow.transition(conn, draft_id, req.to_state, user, reason=req.reason)
    except workflow.WorkflowError as e:
        raise HTTPException(status_code=_ERROR_STATUS.get(e.code, 400), detail=e.message)
    return {
        **d.to_dict(),
        "audit_trail": [ev.to_dict() for ev in l5_store.audit_trail(conn, draft_id)],
    }
