"""Social router — exposes Layer 4 (social intelligence): sentiment snapshots, emerging
narratives, and an on-demand run.

`layer4_status` is honest by construction:
  - "not_built"  the layer4 tables don't exist yet (should not happen once migrated)
  - "empty"      built and reachable, but no snapshots generated yet (no fabricated numbers)
  - "ready"      real snapshots present
The frontend renders distinct states off this — we never dress up "ran and found nothing"
as data.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.layer4_social import pipeline as l4_pipeline
from backend.layer4_social import store as l4_store
from ..auth import require_token
from ..deps import social_conn
from ..run_lock import guard

router = APIRouter(prefix="/api/social", tags=["social"], dependencies=[Depends(require_token)])


@router.get("/snapshots")
def snapshots(conn=Depends(social_conn)) -> dict:
    snaps = l4_store.load_snapshots(conn)
    return {
        "layer4_status": "ready" if snaps else "empty",
        "snapshots": [s.to_dict() for s in snaps],
    }


@router.get("/narratives")
def narratives(conn=Depends(social_conn)) -> dict:
    narrs = l4_store.load_narratives(conn)
    return {"narratives": [n.to_dict() for n in narrs]}


@router.post("/run")
def run_social() -> dict:
    """Fetch -> store -> sentiment -> spike over the enabled social sources.
    409 if a social run is already in progress."""
    with guard("social"):
        return l4_pipeline.run()
