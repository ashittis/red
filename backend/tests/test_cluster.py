"""Layer 2 clustering — offline tests on SYNTHETIC multi-article fixtures.

These deliberately do NOT use the live ingested.db: with only a handful of real
ready articles every cluster would be a singleton, proving nothing about grouping.
The synthetic fixtures below construct real multi-outlet events so cluster_events()
is actually exercised. Passing here = the clustering logic is correct; validating
clustering on REAL coverage requires real-volume Layer 1 ingestion (see
docs/layer1_feed_fix_plan.md).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from backend.layer1_ingestion.schema import IngestedArticle, content_hash, make_article_id
from backend.layer2_narrative.cluster import cluster_events, passes_significance

BASE = datetime(2026, 6, 22, 9, 0, tzinfo=timezone.utc)


def _art(slug, topics, *, hours=0, source="the_hindu_tn", relevance=0.8,
         salience="general", dedup=None, stance="opportunity"):
    url = f"https://x.test/{slug}"
    pub = (BASE + timedelta(hours=hours)).isoformat()
    return IngestedArticle(
        id=make_article_id(url), source_id=source, source_name=source, source_type="media",
        title=slug.replace("-", " "), raw_text=f"body {slug}", raw_language="en",
        content_hash=content_hash(slug, slug), fetched_at=pub, url=url, published_at=pub,
        status="ready", translated_text=f"body {slug}", dmk_relevance_score=relevance,
        dmk_stance=stance, salience=salience, topic_tags=topics, dedup_cluster_id=dedup,
    )


def test_shared_topic_in_window_forms_one_event():
    arts = [
        _art("neet-hindu", ["education_policy"], hours=0, source="the_hindu_tn"),
        _art("neet-tamil", ["education_policy"], hours=10, source="hindu_tamil"),
        _art("neet-nie", ["education_policy", "social_justice"], hours=20, source="nie_tn"),
    ]
    events = cluster_events(arts, window_hours=72)
    assert len(events) == 1
    e = events[0]
    assert len(e.members) == 3
    assert e.primary_topic == "education_policy"   # most common topic
    assert set(e.article_ids) == {a.id for a in arts}
    assert len(e.source_names) == 3                 # 3 distinct outlets


def test_distinct_topics_stay_separate():
    arts = [
        _art("neet", ["education_policy"], hours=0),
        _art("cauvery", ["state_autonomy"], hours=2),
    ]
    events = cluster_events(arts, window_hours=72)
    assert len(events) == 2
    assert {e.primary_topic for e in events} == {"education_policy", "state_autonomy"}


def test_same_topic_outside_window_does_not_merge():
    arts = [
        _art("neet-day1", ["education_policy"], hours=0),
        _art("neet-day5", ["education_policy"], hours=120),  # 5 days later
    ]
    events = cluster_events(arts, window_hours=72)
    assert len(events) == 2


def test_dedup_cluster_merges_even_without_shared_topic():
    canon = _art("storyA", ["education_policy"], hours=0)
    # Different topic tag, but Layer 1 marked it a near-dup of canon.
    dup = _art("storyA-dup", ["governance"], hours=3, dedup=canon.id)
    events = cluster_events([canon, dup], window_hours=72)
    assert len(events) == 1
    assert len(events[0].members) == 2


def test_top_k_caps_members_but_aggregates_all():
    arts = [_art(f"a{i}", ["education_policy"], hours=i, relevance=0.5 + i * 0.1) for i in range(5)]
    events = cluster_events(arts, window_hours=72, top_k=2)
    e = events[0]
    assert len(e.members) == 2                      # capped
    assert e.agg_relevance >= 0.8                    # aggregate over ALL (max relevance kept)


def test_significance_gate():
    high = cluster_events([_art("a", ["education_policy"], salience="high", relevance=0.3)])[0]
    assert passes_significance(high)                 # high salience passes regardless
    lowrel = cluster_events([_art("b", ["governance"], salience="general", relevance=0.3)])[0]
    assert not passes_significance(lowrel)           # general + 0.3 < 0.6 default
    okrel = cluster_events([_art("c", ["governance"], salience="general", relevance=0.7)])[0]
    assert passes_significance(okrel)
