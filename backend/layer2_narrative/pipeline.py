"""Pipeline orchestration: load ready articles -> cluster -> significance gate ->
generate brief -> validate -> store.

Reads Layer 1's ingested.db (read-only) and writes Layer 2's narratives.db. Per-
event error isolation: one failed GPT call never kills the run. Every run writes a
manifest with stage counts so silent degradation (0 events, all-flagged, all-failed)
is visible.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from backend.common.config import ROOT, settings
from backend.layer1_ingestion import store as l1_store
from . import store as l2_store
from .cluster import cluster_events, passes_significance
from .narrative import generate_brief
from .schema import Event, make_event_id

log = logging.getLogger("layer2.pipeline")


def _load_ready(since: Optional[str]):
    """Read Layer 1 ready articles (read-only connection)."""
    conn = l1_store.connect()
    try:
        return l1_store.load_ready_items(conn, since=since)
    finally:
        conn.close()


def run(
    since: Optional[str] = None, limit: Optional[int] = None,
    topic: Optional[str] = None, force: bool = False,
) -> dict:
    """Generate briefs for clustered, significant events. Returns a summary."""
    summary = {
        "ready_loaded": 0, "events": 0, "gated_out": 0,
        "skipped_seen": 0, "generated": 0, "flagged": 0, "failed": 0,
    }

    articles = _load_ready(since)
    summary["ready_loaded"] = len(articles)
    if topic:
        articles = [a for a in articles if topic in (a.topic_tags or [])]

    events = cluster_events(articles)
    if topic:
        events = [e for e in events if e.primary_topic == topic or topic in e.topics]
    summary["events"] = len(events)

    # Significance gate (cheap, before any LLM call).
    significant = [e for e in events if passes_significance(e)]
    summary["gated_out"] = len(events) - len(significant)
    if limit is not None:
        significant = significant[:limit]

    l2_store.init_db()
    conn = l2_store.connect()
    try:
        for event in significant:
            bid = make_event_id(event.primary_topic, event.article_ids)
            if not force and l2_store.seen(conn, bid):
                summary["skipped_seen"] += 1
                continue
            try:
                brief = generate_brief(event)
                l2_store.upsert(conn, brief)
                summary["generated"] += 1
                if brief.status == "flagged":
                    summary["flagged"] += 1
                log.info("brief %s [%s] topic=%s n=%d verdict=%s",
                         brief.id, brief.status, brief.primary_topic, brief.n_articles,
                         (brief.ideology or {}).get("verdict", "-"))
            except Exception as e:  # per-event isolation
                summary["failed"] += 1
                log.error("brief generation failed for event %s: %s", bid, e)
    finally:
        conn.close()

    _write_manifest(summary, significant)
    return summary


def regenerate_event(event_id: str) -> Optional[dict]:
    """Regenerate a single existing brief by id (forces a fresh GPT call).
    Returns a summary dict, or None if the brief id isn't found in the store."""
    conn = l2_store.connect()
    try:
        l2_store.init_db(conn)
        existing = l2_store.get(conn, event_id)
        if existing is None:
            return None
        # Rebuild the event from the stored brief's source articles.
        l1conn = l1_store.connect()
        try:
            members = [m for aid in existing.article_ids if (m := l1_store.get(l1conn, aid))]
        finally:
            l1conn.close()
        if not members:
            log.error("no source articles found for brief %s — cannot regenerate", event_id)
            return None
        event = Event(
            primary_topic=existing.primary_topic, members=members,
            article_ids=existing.article_ids, topics=existing.topics,
            salience=existing.salience, agg_relevance=existing.agg_relevance,
            window_start=existing.window_start, window_end=existing.window_end,
            opposition_beneficiary=existing.opposition_beneficiary,
            policy_areas=existing.policy_areas, constituency_tags=existing.constituency_tags,
        )
        brief = generate_brief(event)
        l2_store.upsert(conn, brief)
        log.info("regenerated brief %s [%s]", brief.id, brief.status)
        return {"generated": 1, "flagged": int(brief.status == "flagged")}
    finally:
        conn.close()


def _write_manifest(summary: dict, events: list[Event]) -> None:
    mdir = ROOT / settings()["layer2"]["store"]["manifest_dir"]
    mdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc)
    record = {
        "run_at": ts.isoformat(),
        "counts": summary,
        "topics": sorted({e.primary_topic for e in events}),
    }
    fname = mdir / f"run_{ts.strftime('%Y%m%dT%H%M%S')}.json"
    fname.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("manifest: %s", fname)
