"""Leaders router — wraps Layer 3 (leader) profiles + store + pipeline.

`photo_url` is always null (no photos sourced — the frontend renders an initials avatar).
The roster/profile aggregates (`brief_count_30d`, `validated_count`, `flagged_count`,
`recent_briefs`, aggregated `policy_areas`) don't live on the dataclasses — they're derived
here from `load_leader_briefs`, which is the only place this read-layer does light shaping.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.layer3_leader import pipeline as l3_pipeline
from backend.layer3_leader import profiles as l3_profiles
from backend.layer3_leader import store as l3_store
from ..auth import require_token
from ..deps import leaders_conn
from ..run_lock import guard

router = APIRouter(prefix="/api/leaders", tags=["leaders"], dependencies=[Depends(require_token)])


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


@router.get("")
def list_leaders(conn=Depends(leaders_conn)) -> list[dict]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    out = []
    for prof in l3_profiles.list_profiles():
        briefs = l3_store.load_leader_briefs(conn, leader_id=prof.leader_id)
        recent = sum(1 for b in briefs if (dt := _parse_dt(b.created_at)) and dt >= cutoff)
        out.append({
            "id": prof.leader_id,
            "name": prof.name,
            "role": prof.role,
            "photo_url": prof.photo_url,
            "brief_count_30d": recent,
        })
    return out


@router.get("/{leader_id}")
def get_leader(leader_id: str, conn=Depends(leaders_conn)) -> dict:
    prof = l3_profiles.get_profile(leader_id)
    if prof is None:
        raise HTTPException(status_code=404, detail=f"no leader profile {leader_id!r}")
    briefs = l3_store.load_leader_briefs(conn, leader_id=leader_id)
    briefs.sort(key=lambda b: b.created_at or "", reverse=True)

    # policy_areas aggregated across this leader's briefs; fall back to the profile's.
    agg_areas: list[str] = []
    for b in briefs:
        for a in b.policy_areas:
            if a not in agg_areas:
                agg_areas.append(a)
    if not agg_areas:
        agg_areas = list(prof.policy_areas)

    data = asdict(prof)
    data.update({
        "id": prof.leader_id,
        "photo_url": prof.photo_url,
        "policy_areas": agg_areas,
        "validated_count": sum(1 for b in briefs if b.status == "validated"),
        "flagged_count": sum(1 for b in briefs if b.status == "flagged"),
        "recent_briefs": [
            {"leader_brief_id": b.id, "brief_id": b.brief_id, "date": b.created_at,
             "topic": b.primary_topic, "status": b.status}
            for b in briefs[:20]
        ],
    })
    return data


@router.get("/{leader_id}/briefs/{leader_brief_id}")
def get_leader_brief(leader_id: str, leader_brief_id: str, conn=Depends(leaders_conn)) -> dict:
    lb = l3_store.get(conn, leader_brief_id)
    if lb is None or lb.leader_id != leader_id:
        raise HTTPException(status_code=404, detail="no such leader brief for this leader")
    return lb.to_dict()


@router.post("/run")
def run_leaders() -> dict:
    """Wraps Layer 3's batch pipeline.run(). 409 if a leaders run is already in progress."""
    with guard("leaders"):
        return l3_pipeline.run()


class RunOneRequest(BaseModel):
    brief_id: str
    leader_id: str


@router.post("/run-one")
def run_one(req: RunOneRequest) -> dict:
    """Wraps Layer 3's on-demand generate_one(brief_id, leader_id). 409 if a run is active."""
    with guard("leaders"):
        result = l3_pipeline.generate_one(req.brief_id, req.leader_id)
    if result is None:
        raise HTTPException(status_code=404, detail="brief or leader not found")
    return result
