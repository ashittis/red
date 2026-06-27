"""Event clustering — group Layer 1 ready articles into political EVENTS.

One real event (a bill, a controversy) often produces many articles across outlets
within a day or two. Briefing per-article would waste LLM calls and hide that
several signals are one event. We group articles that EITHER share a canonical
topic OR belong to the same Layer 1 `dedup_cluster_id`, bounded by a publish-time
window, then keep the top-K most DMK-relevant members per event.

Pure data transform — no network. (NB: with very few ready articles in the DB,
most clusters are singletons; clustering is exercised meaningfully via synthetic
fixtures in backend/tests/test_cluster.py, not the thin live data.)
"""
from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from backend.common.config import settings
from .schema import Event

if TYPE_CHECKING:
    from backend.layer1_ingestion.schema import IngestedArticle

log = logging.getLogger("layer2.cluster")


def _time(art: "IngestedArticle") -> Optional[datetime]:
    for stamp in (art.published_at, art.fetched_at):
        if not stamp:
            continue
        try:
            dt = datetime.fromisoformat(stamp)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _within_window(a: "IngestedArticle", b: "IngestedArticle", window_hours: float) -> bool:
    ta, tb = _time(a), _time(b)
    if ta is None or tb is None:
        return True
    return abs((ta - tb).total_seconds()) <= window_hours * 3600


def _share_topic(a: "IngestedArticle", b: "IngestedArticle") -> bool:
    return bool(set(a.topic_tags or []) & set(b.topic_tags or []))


def _same_dedup_cluster(a: "IngestedArticle", b: "IngestedArticle") -> bool:
    # Two articles are the same Layer 1 near-dup cluster if they point at the same
    # canonical, or one IS the other's canonical.
    ids = {a.id, b.id}
    ca, cb = a.dedup_cluster_id, b.dedup_cluster_id
    if ca and ca == cb:
        return True
    return (ca in ids) or (cb in ids) if (ca or cb) else False


def cluster_events(
    articles: list["IngestedArticle"],
    window_hours: Optional[float] = None,
    top_k: Optional[int] = None,
) -> list[Event]:
    """Group articles into Events. Singletons are allowed (an event of one)."""
    cfg = settings()["layer2"]["cluster"]
    window = cfg["window_hours"] if window_hours is None else window_hours
    k = cfg["top_k_articles"] if top_k is None else top_k

    n = len(articles)
    if n == 0:
        return []

    # Union-find over the link relation (shared topic OR same dedup cluster) within window.
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(i: int, j: int) -> None:
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[max(ri, rj)] = min(ri, rj)

    for i in range(n):
        for j in range(i + 1, n):
            a, b = articles[i], articles[j]
            if not _within_window(a, b, window):
                continue
            if _same_dedup_cluster(a, b) or _share_topic(a, b):
                union(i, j)

    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)

    events: list[Event] = []
    for members_idx in groups.values():
        members = [articles[i] for i in members_idx]
        events.append(_build_event(members, k))
    # Most significant events first.
    events.sort(key=lambda e: (e.salience != "high", -e.agg_relevance))
    log.info("clustered %d article(s) into %d event(s)", n, len(events))
    return events


def _build_event(members: list["IngestedArticle"], top_k: int) -> Event:
    # Keep the top-K most relevant members for the brief (but aggregate signal over ALL).
    ranked = sorted(members, key=lambda m: m.dmk_relevance_score, reverse=True)
    kept = ranked[:top_k]

    topic_counts = Counter(t for m in members for t in (m.topic_tags or []))
    primary_topic = topic_counts.most_common(1)[0][0] if topic_counts else "uncategorized"

    times = [t for t in (_time(m) for m in members) if t is not None]
    window_start = min(times).isoformat() if times else None
    window_end = max(times).isoformat() if times else None

    def union(attr: str) -> list[str]:
        seen, out = set(), []
        for m in members:
            for v in (getattr(m, attr) or []):
                if v not in seen:
                    seen.add(v)
                    out.append(v)
        return out

    salience = "high" if any(m.salience == "high" for m in members) else "general"
    agg_relevance = max((m.dmk_relevance_score for m in members), default=0.0)

    return Event(
        primary_topic=primary_topic,
        members=kept,
        article_ids=[m.id for m in kept],
        topics=list(topic_counts.keys()),
        salience=salience,
        agg_relevance=agg_relevance,
        window_start=window_start,
        window_end=window_end,
        opposition_beneficiary=union("opposition_beneficiary"),
        policy_areas=union("policy_areas"),
        constituency_tags=union("constituency_tags"),
    )


def passes_significance(event: Event) -> bool:
    """Cheap pre-generation gate: high salience OR aggregate relevance >= threshold."""
    cfg = settings()["layer2"]["significance"]
    if event.salience == "high":
        return True
    if cfg.get("require_high_salience", False):
        return False
    return event.agg_relevance >= float(cfg.get("min_relevance", 0.6))
