"""Retrieval router — read access to the three corpus modes + voice profiles (Phase 3).

Thin wrappers over the Retrieval Service so the war-room (and later the drafting pipeline)
can surface voice exemplars, the org's stated positioning on a topic, and live
developments, plus build/inspect a leader's VoiceProfile (R-LD-3). Depends on
`current_user` like the other Layer 5 routes.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.layer5_copilot import retrieval
from backend.layer5_copilot.schema import User
from ..auth import current_user
from ..deps import copilot_conn

router = APIRouter(prefix="/api/retrieval", tags=["retrieval"])


@router.get("/voice/{leader_id}")
def get_voice(leader_id: str, n: int = 5, _user: User = Depends(current_user)) -> list[dict]:
    return retrieval.voice(leader_id, n=n)


@router.get("/positioning")
def get_positioning(topic: str, n: int = 5, _user: User = Depends(current_user)) -> list[dict]:
    return retrieval.positioning(topic, n=n)


@router.get("/current")
def get_current(
    topic: str | None = None, since: str | None = None, n: int = 10,
    _user: User = Depends(current_user),
) -> list[dict]:
    return retrieval.current(topic=topic, since=since, n=n)


@router.get("/research")
def get_research(
    leader_id: str, topic: str, n: int = 5, _user: User = Depends(current_user),
) -> dict:
    """Bundle all three modes for one (leader, topic) — the drafting 'research' step."""
    return retrieval.research(leader_id, topic, n=n)


@router.post("/voice-profile/{leader_id}")
def build_voice_profile(
    leader_id: str, n: int = 8, conn=Depends(copilot_conn), _user: User = Depends(current_user),
) -> dict:
    """Build + persist a leader's VoiceProfile and return it (corpus_doc_ids +
    inspectable style_features with exemplar passages)."""
    return retrieval.build_voice_profile(conn, leader_id, n=n).to_dict()
