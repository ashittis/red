"""Pipeline orchestration: load validated L2 briefs -> route to leader(s) ->
generate per-leader bundle -> validate speech -> store.

Reads Layer 2's narratives.db (read-only) and writes Layer 3's leader_briefs.db.
Per-pairing error isolation: one failed GPT call never kills the run. Every run
writes a manifest with stage counts so silent degradation (0 routed, all-flagged,
all-failed) is visible.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from backend.common.config import ROOT, settings
from backend.layer2_narrative import store as l2_store
from . import store as l3_store
from .leader_engine import generate_leader_brief
from .profiles import get_profile, list_profiles, route_brief_to_leaders
from .schema import make_leader_brief_id

log = logging.getLogger("layer3.pipeline")


def _load_validated_briefs(since: Optional[str], topic: Optional[str]):
    """Read Layer 2 validated briefs (read-only connection)."""
    conn = l2_store.connect()
    try:
        l2_store.init_db(conn)
        briefs = l2_store.load_briefs(conn, since=since, topic=topic, status="validated")
    finally:
        conn.close()
    return briefs


def run(
    since: Optional[str] = None, topic: Optional[str] = None,
    leader_id: Optional[str] = None, limit: Optional[int] = None, force: bool = False,
) -> dict:
    """Generate leader briefs for validated events, routed to matching leaders.
    If leader_id is given, only that leader is considered (still routed — the brief
    must actually match). Returns a summary."""
    summary = {
        "briefs_loaded": 0, "routed": 0, "unrouted": 0,
        "pairings": 0, "skipped_seen": 0, "generated": 0, "flagged": 0, "failed": 0,
    }

    briefs = _load_validated_briefs(since, topic)
    summary["briefs_loaded"] = len(briefs)

    profiles = list_profiles()
    if leader_id:
        profiles = [p for p in profiles if p.leader_id == leader_id]
        if not profiles:
            log.error("no profile found with leader_id %r", leader_id)
            return summary

    # Route every brief to its matching leader(s); collect (brief, profile) pairings.
    pairings = []
    for brief in briefs:
        matches = route_brief_to_leaders(brief, profiles)
        if not matches:
            summary["unrouted"] += 1
            log.info("brief %s [%s] routed to no leader", brief.id, brief.primary_topic)
            continue
        summary["routed"] += 1
        for profile, score in matches:
            pairings.append((brief, profile, score))

    if limit is not None:
        pairings = pairings[:limit]
    summary["pairings"] = len(pairings)

    l3_store.init_db()
    conn = l3_store.connect()
    try:
        for brief, profile, score in pairings:
            lbid = make_leader_brief_id(brief.id, profile.leader_id)
            if not force and l3_store.seen(conn, lbid):
                summary["skipped_seen"] += 1
                continue
            try:
                lb = generate_leader_brief(brief, profile)
                l3_store.upsert(conn, lb)
                summary["generated"] += 1
                if lb.status == "flagged":
                    summary["flagged"] += 1
                log.info("leader-brief %s [%s] leader=%s topic=%s score=%d verdict=%s",
                         lb.id, lb.status, lb.leader_id, lb.primary_topic, score,
                         (lb.ideology or {}).get("verdict", "-"))
            except Exception as e:  # per-pairing isolation
                summary["failed"] += 1
                log.error("leader-brief generation failed for %s x %s: %s",
                          brief.id, profile.leader_id, e)
    finally:
        conn.close()

    _write_manifest(summary, pairings)
    return summary


def generate_one(brief_id: str, leader_id: str, force: bool = True) -> Optional[dict]:
    """On-demand single pairing (strategist picks brief + leader), bypassing routing.
    Returns a summary dict, or None if the brief or leader can't be found."""
    profile = get_profile(leader_id)
    if profile is None:
        log.error("no profile found with leader_id %r", leader_id)
        return None

    l2conn = l2_store.connect()
    try:
        l2_store.init_db(l2conn)
        brief = l2_store.get(l2conn, brief_id)
    finally:
        l2conn.close()
    if brief is None:
        log.error("no narrative brief found with id %r", brief_id)
        return None

    l3_store.init_db()
    conn = l3_store.connect()
    try:
        lbid = make_leader_brief_id(brief.id, profile.leader_id)
        if not force and l3_store.seen(conn, lbid):
            return {"skipped_seen": 1, "id": lbid}
        lb = generate_leader_brief(brief, profile)
        l3_store.upsert(conn, lb)
        log.info("leader-brief %s [%s] (on-demand) leader=%s", lb.id, lb.status, lb.leader_id)
        return {"generated": 1, "flagged": int(lb.status == "flagged"), "id": lb.id, "status": lb.status}
    finally:
        conn.close()


def _write_manifest(summary: dict, pairings: list) -> None:
    mdir = ROOT / settings()["layer3"]["store"]["manifest_dir"]
    mdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc)
    record = {
        "run_at": ts.isoformat(),
        "counts": summary,
        "leaders": sorted({p.leader_id for _, p, _ in pairings}),
        "topics": sorted({b.primary_topic for b, _, _ in pairings}),
    }
    fname = mdir / f"run_{ts.strftime('%Y%m%dT%H%M%S')}.json"
    fname.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("manifest: %s", fname)
