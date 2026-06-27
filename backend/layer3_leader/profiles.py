"""Leader profile registry + brief->leader routing.

Profiles are hand-authored `profiles/<leader_id>.json` reference files. They are
loaded once, validated against the closed POLICY_AREAS vocab, and cached.

Routing is Layer 3's own concern: a NarrativeBrief carries no `relevant_leader`
(that field lives only on Layer 1 articles and is dropped at the L2 boundary), so
this module decides which leader(s) a brief belongs to by closed-vocab overlap —
shared policy_areas, shared canonical topics, and constituency match. This keeps
Layer 3 additive: it never modifies Layer 2.
"""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from backend.common.config import ROOT, settings
from .schema import LeaderProfile

if TYPE_CHECKING:
    from backend.layer2_narrative.schema import NarrativeBrief

log = logging.getLogger("layer3.profiles")


def profiles_dir() -> Path:
    return ROOT / settings()["layer3"]["profiles"]["dir"]


@lru_cache(maxsize=1)
def load_profiles() -> dict[str, LeaderProfile]:
    """Load + validate every profiles/*.json into {leader_id: LeaderProfile}.
    A malformed or unreadable file is skipped with a warning — never fatal."""
    out: dict[str, LeaderProfile] = {}
    pdir = profiles_dir()
    if not pdir.is_dir():
        log.warning("profiles dir not found: %s", pdir)
        return out
    for path in sorted(pdir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            log.warning("skipping unreadable profile %s: %s", path.name, e)
            continue
        if not isinstance(data, dict) or not data.get("leader_id"):
            log.warning("skipping profile %s: missing leader_id", path.name)
            continue
        prof = LeaderProfile.from_dict(data, source=path.name).validate(source=path.name)
        if prof.leader_id != path.stem:
            log.warning("profile %s: leader_id %r != filename stem %r (using leader_id)",
                        path.name, prof.leader_id, path.stem)
        out[prof.leader_id] = prof
    log.info("loaded %d leader profile(s): %s", len(out), ", ".join(sorted(out)))
    return out


def list_profiles() -> list[LeaderProfile]:
    return list(load_profiles().values())


def get_profile(leader_id: str) -> Optional[LeaderProfile]:
    return load_profiles().get(leader_id)


def _norm(s: str) -> str:
    return (s or "").strip().lower()


def route_score(brief: "NarrativeBrief", profile: LeaderProfile) -> int:
    """Closed-vocab overlap between a brief and a leader: shared policy_areas +
    shared canonical topics + constituency match (brief tag == leader's
    constituency/assembly segment). Higher = stronger fit."""
    score = 0
    score += len(set(brief.policy_areas or []) & set(profile.policy_areas or []))
    score += len(set(brief.topics or []) & set(profile.topics or []))
    leader_places = {_norm(profile.constituency), _norm(profile.assembly_segment)} - {""}
    score += sum(1 for c in (brief.constituency_tags or []) if _norm(c) in leader_places)
    return score


def route_brief_to_leaders(
    brief: "NarrativeBrief",
    profiles: Optional[list[LeaderProfile]] = None,
    min_overlap: Optional[int] = None,
) -> list[tuple[LeaderProfile, int]]:
    """Rank leaders whose overlap with the brief meets the threshold (desc by score,
    then leader_id for stability). Empty list => the brief is 'unrouted'."""
    if profiles is None:
        profiles = list_profiles()
    if min_overlap is None:
        min_overlap = settings()["layer3"]["routing"].get("min_overlap", 1)
    scored = [(p, route_score(brief, p)) for p in profiles]
    matched = [(p, s) for p, s in scored if s >= min_overlap]
    matched.sort(key=lambda ps: (-ps[1], ps[0].leader_id))
    return matched
