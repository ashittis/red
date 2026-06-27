"""Seed importer — build Layer 5 Issues + Developments from the existing L1/L2 stores.

The News workflow (PRD I.5.3) needs durable Issues with a timeline of dated, sourced
Developments. We already have both upstream: Layer 2 NarrativeBriefs cluster events under a
canonical `primary_topic`, and Layer 1 IngestedArticles are the dated, sourced items tagged
with those same canonical topics. So an Issue == a canonical topic, and a Development == a
ready L1 article attached to the Issues its topic_tags name.

Read-only against ingested.db / narratives.db; writes only copilot.db. Idempotent (ids are
deterministic from the topic / article url). Issue.title is the canonical topic id — the UI
prettifies it with the same topicLabel() helper the briefs/leaders screens already use.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from backend.layer1_ingestion import store as l1_store
from backend.layer2_narrative import store as l2_store

from . import store
from .schema import Development, Issue, make_development_id, make_issue_id

log = logging.getLogger("layer5.seed_news")


def import_news(copilot_conn=None) -> dict:
    """Create one Issue per canonical topic seen in L2 briefs or L1 ready articles, and a
    Development per ready article attached to its topics' Issues. Returns a summary."""
    own = copilot_conn is None
    copilot_conn = copilot_conn or store.connect()
    l1_conn = l1_store.connect()
    l2_conn = l2_store.connect()
    issues = devs = 0
    try:
        store.init_db(copilot_conn)
        l1_store.init_db(l1_conn)
        l2_store.init_db(l2_conn)

        briefs = l2_store.load_briefs(l2_conn)
        articles = l1_store.load_ready_items(l1_conn)

        # 1) Issues — union of brief primary_topics and article topic_tags.
        summary_by_topic: dict[str, str] = {}
        for b in briefs:
            summary_by_topic.setdefault(b.primary_topic, b.significance or "")
        topics = set(summary_by_topic) | {t for a in articles for t in (a.topic_tags or [])}
        topics.discard("")
        now = datetime.now(timezone.utc).isoformat()
        issue_id_by_topic: dict[str, str] = {}
        for topic in sorted(topics):
            iid = make_issue_id(topic)
            issue_id_by_topic[topic] = iid
            if store.get_issue(copilot_conn, iid) is None:
                issues += 1
            store.upsert_issue(copilot_conn, Issue(
                id=iid, title=topic, summary=summary_by_topic.get(topic, ""),
                status="open", created_at=now,
            ))

        # 2) Developments — each ready article attached to the Issues its topics name.
        for a in articles:
            issue_ids = [issue_id_by_topic[t] for t in (a.topic_tags or []) if t in issue_id_by_topic]
            if not issue_ids:
                continue
            store.upsert_development(copilot_conn, Development(
                id=make_development_id(a.url or a.id, a.title),
                title=a.title, issue_ids=issue_ids, source_url=a.url,
                publisher=a.source_name, published_at=a.published_at,
                body=a.dmk_framing or "",
            ))
            devs += 1
    finally:
        l1_conn.close()
        l2_conn.close()
        if own:
            copilot_conn.close()
    log.info("news seed: %d issues, %d developments", issues, devs)
    return {"issues": issues, "developments": devs}
