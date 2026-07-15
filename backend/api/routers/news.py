"""News workflow router — Issues, Developments, and Projections (Layer 5 Phase 5).

The News workflow (PRD I.5.3): developments are grouped by Issue; a team captures *how* to
respond as a structured Projection (who / tone / framing / projection / humor), and a draft
is generated FROM that projection. Changing the projection and regenerating is just an
upsert + a second generate call (R-NW-4).

Read routes list issues (with counts) and an issue's developments + projections. Write
routes upsert a projection and generate a draft from one. All depend on `current_user`.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.layer5_copilot import orchestrator
from backend.layer5_copilot import seed_news
from backend.layer5_copilot import store as l5_store
from backend.layer5_copilot import timeline
from backend.layer5_copilot.schema import Projection, User, make_projection_id
from ..auth import current_user
from ..deps import copilot_conn

router = APIRouter(prefix="/api", tags=["news"])


@router.get("/issues")
def list_issues(conn=Depends(copilot_conn), _user: User = Depends(current_user)) -> list[dict]:
    devs = l5_store.list_developments(conn)
    projs = l5_store.list_projections(conn)
    dev_count: dict[str, int] = {}
    for d in devs:
        for iid in d.issue_ids:
            dev_count[iid] = dev_count.get(iid, 0) + 1
    proj_count: dict[str, int] = {}
    for p in projs:
        proj_count[p.issue_id] = proj_count.get(p.issue_id, 0) + 1
    out = []
    for i in l5_store.list_issues(conn):
        out.append({
            **i.to_dict(),
            "development_count": dev_count.get(i.id, 0),
            "projection_count": proj_count.get(i.id, 0),
        })
    return out


@router.get("/issues/{issue_id}")
def get_issue(
    issue_id: str, conn=Depends(copilot_conn), _user: User = Depends(current_user),
) -> dict:
    issue = l5_store.get_issue(conn, issue_id)
    if issue is None:
        raise HTTPException(status_code=404, detail=f"no issue {issue_id!r}")
    return {
        **issue.to_dict(),
        "developments": [d.to_dict() for d in l5_store.list_developments(conn, issue_id=issue_id)],
        "projections": [p.to_dict() for p in l5_store.list_projections(conn, issue_id=issue_id)],
    }


@router.get("/issues/{issue_id}/timeline")
def get_issue_timeline(
    issue_id: str, social: bool = True,
    conn=Depends(copilot_conn), _user: User = Depends(current_user),
) -> dict:
    """The per-issue intelligence timeline (#5+#6): developments + narrative briefs over
    time + prior drafts + (read-only) social spikes, newest first."""
    tl = timeline.assemble(conn, issue_id, include_social=social)
    if tl is None:
        raise HTTPException(status_code=404, detail=f"no issue {issue_id!r}")
    return tl


@router.post("/issues/seed")
def seed(conn=Depends(copilot_conn), _user: User = Depends(current_user)) -> dict:
    """Build Issues + Developments from the L1/L2 stores (idempotent)."""
    return seed_news.import_news(conn)


class ProjectionRequest(BaseModel):
    issue_id: str
    leader_id: str                       # "who" responds (R-NW-3)
    stance: str = ""
    tone: str = ""
    framing: str = ""
    humor_level: float = Field(default=0.0, ge=0.0, le=1.0)


@router.post("/projections")
def upsert_projection(
    req: ProjectionRequest, conn=Depends(copilot_conn), _user: User = Depends(current_user),
) -> dict:
    """Create or update a Projection (id is deterministic from issue+leader, so editing the
    same pairing updates it rather than duplicating)."""
    if l5_store.get_issue(conn, req.issue_id) is None:
        raise HTTPException(status_code=404, detail=f"no issue {req.issue_id!r}")
    p = Projection(
        id=make_projection_id(req.issue_id, req.leader_id), issue_id=req.issue_id,
        leader_id=req.leader_id, stance=req.stance, tone=req.tone, framing=req.framing,
        humor_level=req.humor_level,
    )
    l5_store.upsert_projection(conn, p)
    return p.to_dict()


@router.post("/projections/{projection_id}/draft")
def draft_from_projection(
    projection_id: str, conn=Depends(copilot_conn), user: User = Depends(current_user),
) -> dict:
    """Generate a draft that inherits this Projection (R-NW-3/4). Call again after editing
    the projection to regenerate. Topic is the Issue's canonical topic."""
    proj = l5_store.get_projection(conn, projection_id)
    if proj is None:
        raise HTTPException(status_code=404, detail=f"no projection {projection_id!r}")
    issue = l5_store.get_issue(conn, proj.issue_id)
    if issue is None:
        raise HTTPException(status_code=404, detail=f"projection's issue {proj.issue_id!r} is gone")
    try:
        return orchestrator.generate(conn, proj.leader_id, issue.title, user, projection=proj)
    except orchestrator.OrchestratorError as e:
        status = 502 if e.code == "generation_failed" else 400
        raise HTTPException(status_code=status, detail=e.message)
