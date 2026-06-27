"""Pipeline orchestration: fetch -> dedup -> translate -> enrich -> store.

Per-item error isolation throughout — one malformed item from a flaky fetcher,
one failed Gemini call, never kills a run. Every run writes a manifest with
per-stage counts so silent degradation (a stale feed, dedup collapse, enrichment
all-failing) is visible instead of discovered downstream.

Only CANONICAL items (cluster representatives + singletons) are translated and
enriched — duplicates are stored marked (status='deduped') so the multi-outlet
coverage signal is preserved without paying to enrich the same story N times.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from backend.common.config import ROOT, settings
from . import store
from .dedup import canonical_items, deduplicate
from .enrich import enrich_item
from .fetchers import fetcher_for
from .schema import IngestedArticle, content_hash, make_article_id
from .sources import get_source, load_sources
from .translate import translate_to_english

log = logging.getLogger("layer1.pipeline")


# --------------------------------------------------------------------------- #
# Fetching
# --------------------------------------------------------------------------- #

def _gather(
    source_ids: Optional[list[str]] = None,
    source_types: Optional[list[str]] = None,
    since: Optional[datetime] = None,
    limit: Optional[int] = None,
) -> list[IngestedArticle]:
    """Pull raw items from the selected sources (or all enabled)."""
    if source_ids:
        sources = [get_source(sid) for sid in source_ids]
    else:
        sources = load_sources(enabled_only=True)
        if source_types:
            sources = [s for s in sources if s["category"] in source_types]

    fetched: list[IngestedArticle] = []
    for src in sources:
        try:
            items = fetcher_for(src).fetch(since=since)
            log.info("source %s -> %d item(s)", src["id"], len(items))
            fetched.extend(items)
        except Exception as e:  # one bad source never sinks the run
            log.error("fetch failed for source %s: %s", src.get("id"), e)
    if limit is not None:
        fetched = fetched[:limit]
    return fetched


def fetch_single_url(url: str, language: str = "en", source_id: str = "adhoc_url") -> IngestedArticle:
    """Minimal single-URL fetch (GET + extract <title> and paragraph text).
    For ad-hoc enrichment of a specific article outside the feed registry."""
    import requests
    from bs4 import BeautifulSoup

    fcfg = settings()["layer1"]["fetch"]
    resp = requests.get(
        url, timeout=fcfg.get("request_timeout_s", 30),
        headers={"User-Agent": fcfg.get("user_agent", "RED-Layer1-Ingestion/0.1")},
    )
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    title = (soup.title.get_text(strip=True) if soup.title else url)[:300]
    paras = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
    body = "\n\n".join(p for p in paras if len(p) > 40) or title
    now = datetime.now(timezone.utc).isoformat()
    return IngestedArticle(
        id=make_article_id(url), source_id=source_id, source_name="Ad-hoc URL",
        source_type="media", title=title, raw_text=body, raw_language=language,
        content_hash=content_hash(title, body), fetched_at=now, url=url, status="raw",
    )


# --------------------------------------------------------------------------- #
# Processing
# --------------------------------------------------------------------------- #

def _process(items: list[IngestedArticle], force: bool = False) -> dict:
    """Run dedup -> translate -> enrich -> store on raw items; return a summary."""
    summary = {
        "fetched": len(items), "skipped_seen": 0, "deduped_out": 0,
        "translated": 0, "enriched_ready": 0, "filtered_out": 0,
        "failed": 0, "stored": 0,
    }
    if not items:
        _write_manifest(summary, items)
        return summary

    store.init_db()
    conn = store.connect()
    try:
        # 1. Hash idempotency — skip items already stored with identical content.
        fresh: list[IngestedArticle] = []
        for art in items:
            if not force and store.seen(conn, art.id, art.content_hash):
                summary["skipped_seen"] += 1
            else:
                fresh.append(art)
        log.info("idempotency: %d fresh, %d already stored", len(fresh), summary["skipped_seen"])

        # 2. Semantic dedup across the fresh batch.
        deduped = deduplicate(fresh)
        canon = canonical_items(deduped)
        duplicates = [a for a in deduped if a.dedup_cluster_id is not None]
        summary["deduped_out"] = len(duplicates)

        # Store duplicates as-is (marked), preserving the coverage signal.
        for dup in duplicates:
            store.upsert(conn, dup)
            summary["stored"] += 1

        # 3. Translate -> enrich -> store each canonical, isolated per item.
        for art in canon:
            try:
                translate_to_english(art)
                if art.translated_text is not None:
                    summary["translated"] += 1
                enrich_item(art)
                if art.status == "ready":
                    summary["enriched_ready"] += 1
                elif art.status == "filtered":
                    summary["filtered_out"] += 1
                store.upsert(conn, art)
                summary["stored"] += 1
                log.info("stored %s [%s] relevance=%.2f stance=%s verdict=%s topics=%s",
                         art.id, art.status, art.dmk_relevance_score, art.dmk_stance,
                         art.ideology.get("verdict", "-"), art.topic_tags)
            except Exception as e:  # per-item isolation
                summary["failed"] += 1
                log.error("processing failed for %s (%s): %s", art.id, art.source_id, e)
    finally:
        conn.close()

    _write_manifest(summary, items)
    return summary


def _write_manifest(summary: dict, items: list[IngestedArticle]) -> None:
    """Append a run-log entry with stage counts (monitoring from day 1)."""
    mdir = ROOT / settings()["layer1"]["store"]["manifest_dir"]
    mdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc)
    record = {
        "run_at": ts.isoformat(),
        "counts": summary,
        "source_ids": sorted({a.source_id for a in items}),
    }
    fname = mdir / f"run_{ts.strftime('%Y%m%dT%H%M%S')}.json"
    fname.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("manifest: %s", fname)


# --------------------------------------------------------------------------- #
# Public entry points
# --------------------------------------------------------------------------- #

def ingest_feed(
    source_id: str, limit: Optional[int] = None,
    since: Optional[datetime] = None, force: bool = False,
) -> dict:
    return _process(_gather(source_ids=[source_id], since=since, limit=limit), force=force)


def ingest_all(
    source_types: Optional[list[str]] = None, limit: Optional[int] = None,
    since: Optional[datetime] = None, force: bool = False,
) -> dict:
    return _process(_gather(source_types=source_types, since=since, limit=limit), force=force)


def ingest_url(url: str, language: str = "en", force: bool = False) -> dict:
    return _process([fetch_single_url(url, language=language)], force=force)
