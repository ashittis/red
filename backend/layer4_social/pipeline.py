"""Pipeline orchestration: fetch -> store -> manifest (the quota-independent slice).

Per-source error isolation throughout — one flaky platform never sinks a run. Every
run writes a manifest with per-stage counts so silent degradation (a dead API key, a
tripped X breaker, an empty feed) is visible instead of discovered downstream.

The sentiment and spike stages are present as NAMED NO-OP STUBS so the orchestration
shape is complete and the seam is obvious — but they make no model calls. They are
deferred until the OpenAI quota is restored and Layers 1-3 are verified at real volume
(see config/settings.yaml `layer4.sentiment` / `layer4.spike`).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from backend.common.config import ROOT, settings
from . import store
from .fetchers import fetcher_for
from .schema import SocialPost
from .sources import get_source, load_sources

log = logging.getLogger("layer4.pipeline")


# --------------------------------------------------------------------------- #
# Fetch
# --------------------------------------------------------------------------- #

def _gather(
    source_ids: Optional[list[str]] = None,
    source_types: Optional[list[str]] = None,
    since: Optional[datetime] = None,
    limit: Optional[int] = None,
) -> list[SocialPost]:
    """Pull raw posts from the selected social sources (or all enabled)."""
    if source_ids:
        sources = [get_source(sid) for sid in source_ids]
    else:
        sources = load_sources(enabled_only=True)
        if source_types:
            sources = [s for s in sources if s["platform"] in source_types]

    fetched: list[SocialPost] = []
    for src in sources:
        try:
            items = fetcher_for(src).fetch(since=since)
            log.info("source %s -> %d post(s)", src["id"], len(items))
            fetched.extend(items)
        except Exception as e:  # one bad source never sinks the run
            log.error("fetch failed for source %s: %s", src.get("id"), e)
    if limit is not None:
        fetched = fetched[:limit]
    return fetched


# --------------------------------------------------------------------------- #
# Deferred stages (stubs — no model calls this phase)
# --------------------------------------------------------------------------- #

def _sentiment_stage(conn, summary: dict) -> None:
    """Two-pass translate(Gemini)+classify(GPT-4o) over the recent window -> SentimentSnapshots.
    Isolated: a model failure logs and yields zero snapshots rather than sinking the run."""
    try:
        from . import sentiment
        snaps = sentiment.run_sentiment(conn)
        summary["snapshots"] = len(snaps)
    except Exception as e:
        log.error("sentiment stage failed: %s", e)
        summary["snapshots"] = 0


def _spike_stage(conn, summary: dict) -> None:
    """Rolling-baseline volume anomaly -> EmergingNarrative, cross-referenced against Layer 2
    briefs. Runs after sentiment so posts carry canonical topic tags."""
    try:
        from . import spike
        narrs = spike.run_spike(conn)
        summary["narratives"] = len(narrs)
    except Exception as e:
        log.error("spike stage failed: %s", e)
        summary["narratives"] = 0


# --------------------------------------------------------------------------- #
# Process
# --------------------------------------------------------------------------- #

def _process(items: list[SocialPost], force: bool = False) -> dict:
    """Store fetched posts (idempotent), run the deferred stage stubs, write a manifest."""
    summary = {
        "fetched": len(items), "skipped_seen": 0, "stored": 0, "failed": 0,
        "snapshots": 0, "narratives": 0,
    }
    store.init_db()
    conn = store.connect()
    try:
        for post in items:
            try:
                if not force and store.seen(conn, post.id):
                    summary["skipped_seen"] += 1
                    continue
                store.upsert_post(conn, post)
                summary["stored"] += 1
            except Exception as e:  # per-item isolation
                summary["failed"] += 1
                log.error("storing failed for %s (%s): %s", post.id, post.source_type, e)
        log.info("idempotency: %d stored, %d already seen", summary["stored"], summary["skipped_seen"])

        _sentiment_stage(conn, summary)
        _spike_stage(conn, summary)
    finally:
        conn.close()

    _write_manifest(summary, items)
    return summary


def _write_manifest(summary: dict, items: list[SocialPost]) -> None:
    """Append a run-log entry with stage counts (monitoring from day 1)."""
    mdir = ROOT / settings()["layer4"]["store"]["manifest_dir"]
    mdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc)
    record = {
        "run_at": ts.isoformat(),
        "counts": summary,
        "source_types": sorted({p.source_type for p in items}),
        "source_names": sorted({p.source_name for p in items}),
    }
    fname = mdir / f"run_{ts.strftime('%Y%m%dT%H%M%S')}.json"
    fname.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("manifest: %s", fname)


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #

def run(
    since: Optional[datetime] = None,
    limit: Optional[int] = None,
    source_types: Optional[list[str]] = None,
    source_ids: Optional[list[str]] = None,
    force: bool = False,
) -> dict:
    """One social-intelligence pass over the enabled (or selected) sources."""
    items = _gather(
        source_ids=source_ids, source_types=source_types, since=since, limit=limit
    )
    return _process(items, force=force)
