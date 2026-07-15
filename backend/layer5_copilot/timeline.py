"""Issue Intelligence (Narrative Tracking #5 + Intelligence Timeline #6).

This is the moat play: instead of bolting on a parallel app, it threads the dated
intelligence the lower layers ALREADY produce into one per-issue chronology, and feeds a
compact "story so far" back into drafting so each new draft is grounded in how the issue
has actually evolved and what this leader has already said about it.

Two things live here:

  assemble(conn, issue_id) -> a merged, time-sorted timeline of typed entries:
      - development  : a dated L1 news item attached to the issue (L5 store)
      - brief        : an L2 NarrativeBrief whose primary_topic is the issue's topic
                       (this ordered set of briefs over time IS the narrative-tracking
                       evolution chain, #5)
      - draft        : a prior draft/speech on the issue + its current review state
      - social_signal: an L4 EmergingNarrative spike on the topic — READ-ONLY input to
                       human judgment (no agent acts on it; never an output path)

  story_context(conn, leader_id, topic) -> the compact grounding the drafting pipeline
      injects into outline/draft prompts: prior recommended frames + this leader's prior
      approved positions on the topic.

It only READS upstream stores (L2 narratives, L4 social) the way seed_news already does;
it writes nothing and adds no new collection or model.
"""
from __future__ import annotations

import logging
from typing import Optional

from backend.layer2_narrative import store as l2_store
from backend.layer4_social import store as l4_store

from . import store
from .schema import APPROVED, ARCHIVED, Issue

log = logging.getLogger("layer5.timeline")


def _entry(ts: Optional[str], kind: str, title: str, summary: str, ref_id: str,
           meta: Optional[dict] = None) -> dict:
    return {"ts": ts or "", "kind": kind, "title": title, "summary": summary,
            "ref_id": ref_id, "meta": meta or {}}


def assemble(conn, issue_id: str, include_social: bool = True) -> Optional[dict]:
    """Build the full per-issue timeline. Returns None if the issue is unknown. The issue's
    canonical topic is `Issue.title` (how seed_news stores it)."""
    issue: Optional[Issue] = store.get_issue(conn, issue_id)
    if issue is None:
        return None
    topic = issue.title

    entries: list[dict] = []

    # 1) Developments — dated L1 news already attached to this issue (L5 store).
    for d in store.list_developments(conn, issue_id=issue_id):
        entries.append(_entry(
            d.published_at, "development", d.title, d.body or "", d.id,
            {"publisher": d.publisher, "source_url": d.source_url}))

    # 2) Narrative briefs over time — the evolution chain (#5). Read L2 by topic.
    l2_conn = l2_store.connect()
    try:
        l2_store.init_db(l2_conn)
        briefs = l2_store.load_briefs(l2_conn, topic=topic)
    finally:
        l2_conn.close()
    for b in briefs:
        frame = (b.recommended_frame or {}).get("en") or b.significance or ""
        entries.append(_entry(
            b.created_at or b.window_end, "brief", f"Narrative brief: {topic}",
            frame, b.id, {"status": b.status, "salience": b.salience}))

    # 3) Prior drafts/speeches on this issue + their current review state.
    for dr in store.head_drafts_for_issue(conn, issue_id):
        pos = (dr.body or {}).get("positioning") or ""
        entries.append(_entry(
            dr.created_at, "draft", f"{dr.type} ({dr.state})", pos, dr.id,
            {"state": dr.state, "leader_id": dr.leader_id, "draft_type": dr.type}))

    # 4) Social signals — READ-ONLY L4 spikes on the topic (monitoring as input only).
    if include_social:
        try:
            l4_conn = l4_store.connect()
            try:
                l4_store.init_db(l4_conn)
                spikes = l4_store.load_narratives(l4_conn, topic=topic)
            finally:
                l4_conn.close()
            for s in spikes:
                entries.append(_entry(
                    s.detected_at, "social_signal",
                    f"Volume spike ×{s.volume_multiplier:g}", s.description, s.id,
                    {"covered_by_brief": s.related_brief_id, "read_only": True}))
        except Exception as e:  # L4 social.db may not exist yet — never break the timeline
            log.warning("skipping social signals for %s: %s", topic, e)

    entries.sort(key=lambda e: e["ts"], reverse=True)  # newest first
    return {
        "issue": issue.to_dict(),
        "topic": topic,
        "entries": entries,
        "counts": _counts(entries),
    }


def _counts(entries: list[dict]) -> dict:
    out: dict[str, int] = {}
    for e in entries:
        out[e["kind"]] = out.get(e["kind"], 0) + 1
    return out


def story_context(conn, leader_id: str, topic: str, n: int = 3) -> dict:
    """The compact 'story so far' drafting injects into its prompts (the moat compounding):
    the most recent recommended frames on the topic, and this leader's own PRIOR APPROVED
    positions on it — so a new draft builds on the narrative instead of restarting it."""
    l2_conn = l2_store.connect()
    try:
        l2_store.init_db(l2_conn)
        briefs = l2_store.load_briefs(l2_conn, topic=topic)
    finally:
        l2_conn.close()
    prior_frames = [
        (b.recommended_frame or {}).get("en") or b.significance
        for b in briefs[:n]
        if (b.recommended_frame or {}).get("en") or b.significance
    ]
    prior_positions = [
        (d.body or {}).get("positioning")
        for d in store.head_drafts(conn, leader_id=leader_id)
        if d.primary_topic == topic and d.state in (APPROVED, ARCHIVED)
        and (d.body or {}).get("positioning")
    ][:n]
    return {"prior_frames": prior_frames, "prior_positions": prior_positions}


def format_story(ctx: dict) -> str:
    """Render story_context for a prompt; empty string when there's no history (so a
    first-ever draft on a topic reads cleanly)."""
    frames = ctx.get("prior_frames") or []
    positions = ctx.get("prior_positions") or []
    if not frames and not positions:
        return ""
    lines = ["The story so far (build on this; do not contradict prior approved positions):"]
    for f in frames:
        lines.append(f"- prior frame: {f}")
    for p in positions:
        lines.append(f"- this leader's prior approved position: {p}")
    return "\n".join(lines)
