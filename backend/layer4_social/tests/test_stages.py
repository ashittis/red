"""Offline tests for the Layer 4 sentiment-aggregation and spike-detection stages.

The LLM passes (translate/classify) are NOT exercised here — those need a funded model
and are integration-tested separately. What matters offline is the deterministic math:
that aggregation counts/vocab are correct, and that spike detection fires on a genuine
volume anomaly and stays quiet on steady traffic. No network.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from backend.layer4_social import sentiment, spike, store
from backend.layer4_social.schema import SENTIMENT_LABELS, SocialPost, make_post_id


def _post(sid: str, *, topics: list[str], posted: datetime, lang: str = "en") -> SocialPost:
    return SocialPost(
        id=make_post_id("reddit", sid),
        source_type="reddit",
        source_id=sid,
        source_name="r/tamilnadu",
        raw_text=f"post {sid}",
        raw_language=lang,
        fetched_at=posted.isoformat(),
        posted_at=posted.isoformat(),
        related_topic_tags=topics,
    )


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    db = tmp_path / "social.db"
    monkeypatch.setattr(store, "db_path", lambda: db)
    conn = store.connect()
    store.init_db(conn)
    yield conn
    conn.close()


# --------------------------------------------------------------------------- #
# Sentiment aggregation (pure)
# --------------------------------------------------------------------------- #

def test_aggregate_counts_and_vocab():
    now = datetime(2026, 6, 25, 12, tzinfo=timezone.utc)
    posts = [
        _post("a", topics=["education_policy"], posted=now),
        _post("b", topics=["education_policy"], posted=now),
        _post("c", topics=["education_policy"], posted=now),
    ]
    labels = {
        posts[0].id: {"sentiment": "positive", "topics": ["education_policy"], "theme": "free buses praised", "dmk_stance": "opportunity"},
        posts[1].id: {"sentiment": "positive", "topics": ["education_policy"], "theme": "free buses praised", "dmk_stance": "opportunity"},
        posts[2].id: {"sentiment": "negative", "topics": ["education_policy"], "theme": "fee hike anger", "dmk_stance": "risk"},
    }
    snaps = sentiment._aggregate(posts, labels, "ws", "we", "gpt-4o", now.isoformat())

    assert len(snaps) == 1
    s = snaps[0]
    assert s.topic == "education_policy"
    assert s.n_posts == 3
    # distribution covers every label bucket and the counts add up to n_posts
    assert set(s.sentiment_distribution) == set(SENTIMENT_LABELS)
    assert s.sentiment_distribution["positive"] == 2
    assert s.sentiment_distribution["negative"] == 1
    assert sum(s.sentiment_distribution.values()) == s.n_posts
    # dominant strategic stance is the majority ("opportunity", 2 of 3)
    assert s.dmk_stance == "opportunity"
    assert "free buses praised" in s.dominant_themes
    assert s.classification_model == "gpt-4o"


def test_aggregate_splits_multi_topic_post():
    now = datetime(2026, 6, 25, 12, tzinfo=timezone.utc)
    posts = [_post("a", topics=["education_policy", "law_and_order"], posted=now)]
    labels = {posts[0].id: {"sentiment": "neutral", "topics": ["education_policy", "law_and_order"], "theme": "", "dmk_stance": "neutral"}}
    snaps = sentiment._aggregate(posts, labels, "ws", "we", "gpt-4o", now.isoformat())
    # one post tagged with two topics contributes to both snapshots
    assert {s.topic for s in snaps} == {"education_policy", "law_and_order"}


# --------------------------------------------------------------------------- #
# Spike detection (temp db, no network)
# --------------------------------------------------------------------------- #

def test_spike_fires_on_anomaly_and_ignores_steady(temp_db, monkeypatch):
    # No Layer 2 lookup over the network — force "uncovered".
    monkeypatch.setattr(spike, "_covering_brief_id", lambda topic: None)
    now = datetime.now(timezone.utc)

    # "hot": 6 posts in the last 2h, only 6 across the prior 6 days -> baseline 1/day,
    # threshold 2.5 -> 6 > 2.5 => spike.
    for i in range(6):
        store.upsert_post(temp_db, _post(f"hot_now{i}", topics=["hot"], posted=now - timedelta(hours=1)))
    for d in range(1, 7):
        store.upsert_post(temp_db, _post(f"hot_old{d}", topics=["hot"], posted=now - timedelta(days=d)))

    # "steady": 4 current posts but a high baseline (30 over 6 days -> 5/day,
    # threshold 12.5) -> 4 < 12.5 => no spike, even though it clears the noise floor.
    for i in range(4):
        store.upsert_post(temp_db, _post(f"st_now{i}", topics=["steady"], posted=now - timedelta(hours=1)))
    for d in range(1, 7):
        for k in range(5):
            store.upsert_post(temp_db, _post(f"st_old{d}_{k}", topics=["steady"], posted=now - timedelta(days=d, minutes=k)))

    narrs = spike.run_spike(temp_db)
    flagged = {n.topic: n for n in narrs}

    assert "hot" in flagged
    assert "steady" not in flagged
    assert flagged["hot"].related_brief_id is None        # uncovered = actionable
    assert flagged["hot"].current_volume == 6.0
    assert flagged["hot"].volume_multiplier > 2.5


def test_spike_respects_noise_floor(temp_db, monkeypatch):
    monkeypatch.setattr(spike, "_covering_brief_id", lambda topic: None)
    now = datetime.now(timezone.utc)
    # Only 2 posts ever for a brand-new topic — below _MIN_CURRENT_POSTS, never flagged.
    for i in range(2):
        store.upsert_post(temp_db, _post(f"tiny{i}", topics=["tiny"], posted=now - timedelta(minutes=10)))
    assert spike.run_spike(temp_db) == []
