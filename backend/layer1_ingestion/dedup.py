"""Dedup — the same story breaks across many outlets; don't process it N times.

Two layers of de-duplication:
  1. Exact (cheap): collapse identical article ids within a batch.
  2. Semantic (the interesting one): embed each item and cluster near-duplicates
     published within a time window, marking non-canonical members with a
     `dedup_cluster_id` pointing at the cluster's canonical item.

We KEEP every item (canonical + duplicates) — heavy multi-outlet coverage is
itself a signal Layer 2 may want. Duplicates are marked, not discarded; the
pipeline only enriches canonical items to save tokens.

Embedding choice: ALL items go through the multilingual e5 embedder (a single
comparable vector space across Tamil + English). We must NOT mix OpenAI English
vectors with e5 vectors — different spaces, distances meaningless. e5 vectors are
L2-normalized, so a dot product IS cosine similarity.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from backend.common.config import settings
from backend.common.llm_clients import embed_multilingual
from .schema import IngestedArticle

log = logging.getLogger("layer1.dedup")


def _embed_text(art: IngestedArticle) -> str:
    """Representative slice for similarity (title carries most of the signal)."""
    return f"{art.title}. {art.raw_text}"[:1000]


def _parse_time(art: IngestedArticle) -> Optional[datetime]:
    for stamp in (art.published_at, art.fetched_at):
        if not stamp:
            continue
        try:
            dt = datetime.fromisoformat(stamp)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _within_window(a: IngestedArticle, b: IngestedArticle, window_hours: float) -> bool:
    ta, tb = _parse_time(a), _parse_time(b)
    if ta is None or tb is None:
        return True  # unknown timing -> allow comparison rather than miss a dup
    return abs((ta - tb).total_seconds()) <= window_hours * 3600


def _canonical_index(cluster: list[int], items: list[IngestedArticle]) -> int:
    """Pick the canonical member: longest raw_text (most complete coverage),
    tie-broken by earliest publication."""
    def key(i: int):
        t = _parse_time(items[i])
        return (len(items[i].raw_text), -(t.timestamp() if t else 0))
    return max(cluster, key=key)


def deduplicate(
    items: list[IngestedArticle],
    similarity_threshold: Optional[float] = None,
    window_hours: Optional[float] = None,
) -> list[IngestedArticle]:
    """Cluster near-duplicates in `items`; set dedup_cluster_id on non-canonicals.
    Returns all items (status -> 'deduped'). Safe on 0/1 items."""
    cfg = settings()["layer1"]["dedup"]
    thr = cfg["similarity_threshold"] if similarity_threshold is None else similarity_threshold
    window = cfg["window_hours"] if window_hours is None else window_hours

    # 1. Exact-id collapse within the batch (keep first occurrence).
    by_id: dict[str, IngestedArticle] = {}
    for art in items:
        by_id.setdefault(art.id, art)
    unique = list(by_id.values())
    for art in unique:
        art.status = "deduped"
    if len(unique) < 2:
        return unique

    # 2. Semantic clustering via union-find over near-duplicate pairs.
    try:
        import numpy as np
        vecs = np.array(embed_multilingual([_embed_text(a) for a in unique], is_query=False))
    except Exception as e:
        # Embedding failure must not sink ingestion — fall back to exact-only dedup.
        log.error("semantic dedup embedding failed (%s) — exact-id dedup only", e)
        return unique

    parent = list(range(len(unique)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    n = len(unique)
    sims = vecs @ vecs.T  # cosine (vecs are L2-normalized)
    for i in range(n):
        for j in range(i + 1, n):
            if sims[i, j] >= thr and _within_window(unique[i], unique[j], window):
                union(i, j)

    clusters: dict[int, list[int]] = {}
    for i in range(n):
        clusters.setdefault(find(i), []).append(i)

    dup_count = 0
    for members in clusters.values():
        if len(members) < 2:
            continue
        canon = _canonical_index(members, unique)
        unique[canon].dedup_cluster_id = None
        for i in members:
            if i != canon:
                unique[i].dedup_cluster_id = unique[canon].id
                dup_count += 1
        log.info("dedup cluster of %d -> canonical %s (%s)",
                 len(members), unique[canon].id, unique[canon].source_id)

    log.info("dedup: %d item(s) -> %d canonical, %d duplicate(s) marked",
             n, n - dup_count, dup_count)
    return unique


def canonical_items(items: list[IngestedArticle]) -> list[IngestedArticle]:
    """The items worth enriching (cluster canonicals + singletons)."""
    return [a for a in items if a.dedup_cluster_id is None]
