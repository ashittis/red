"""Offline unit tests — schema round-trip, deterministic ids, closed-vocab reuse,
and the social-source registry. No network."""
from __future__ import annotations

from backend.layer1_ingestion.schema import DMK_STANCES
from backend.layer4_social import sources
from backend.layer4_social.schema import (
    EmergingNarrative,
    SentimentSnapshot,
    SocialPost,
    _coerce_one,
    make_narrative_id,
    make_post_id,
    make_snapshot_id,
)


def _post() -> SocialPost:
    return SocialPost(
        id=make_post_id("youtube", "comment:abc123"),
        source_type="youtube", source_id="comment:abc123",
        source_name="Kalaignar TV (YouTube)", raw_text="நல்ல திட்டம்",
        raw_language="ta", fetched_at="2026-06-24T00:00:00+00:00",
        posted_at="2026-06-23T10:00:00+00:00", author_handle="someuser",
        engagement_count=12, related_topic_tags=["education_policy"],
    )


def _snapshot() -> SentimentSnapshot:
    return SentimentSnapshot(
        id=make_snapshot_id("education_policy", "2026-06-23T00:00:00+00:00",
                            "2026-06-24T00:00:00+00:00"),
        topic="education_policy", window_start="2026-06-23T00:00:00+00:00",
        window_end="2026-06-24T00:00:00+00:00", n_posts=40,
        sentiment_distribution={"positive": 10, "negative": 25, "neutral": 5, "mixed": 0},
        dmk_stance="opportunity", dominant_themes=["NEET frustration"],
        sample_post_ids=["sop_aaa", "sop_bbb"],
    )


def _narrative() -> EmergingNarrative:
    return EmergingNarrative(
        id=make_narrative_id("language_policy", "2026-06-24T00:00:00+00:00"),
        topic="language_policy", detected_at="2026-06-24T00:00:00+00:00",
        description="Hindi-imposition chatter spiking", volume_multiplier=3.1,
        baseline_volume=10.0, current_volume=31.0, related_brief_id=None,
    )


def test_post_roundtrip_preserves_fields():
    p = _post()
    back = SocialPost.from_dict(p.to_dict())
    assert back.to_dict() == p.to_dict()
    assert back.related_topic_tags == ["education_policy"]
    assert back.raw_text == "நல்ல திட்டம்"


def test_snapshot_roundtrip_preserves_nested_fields():
    s = _snapshot()
    back = SentimentSnapshot.from_dict(s.to_dict())
    assert back.to_dict() == s.to_dict()
    assert back.sentiment_distribution["negative"] == 25
    # strategic axis reuses Layer 1's EXACT vocab
    assert back.dmk_stance in DMK_STANCES


def test_narrative_roundtrip_and_null_brief():
    n = _narrative()
    back = EmergingNarrative.from_dict(n.to_dict())
    assert back.to_dict() == n.to_dict()
    assert back.related_brief_id is None  # null = no L2 brief covers this yet


def test_ids_deterministic_and_prefixed():
    assert make_post_id("youtube", "comment:abc123") == _post().id
    assert _post().id.startswith("sop_") and len(_post().id) == 4 + 24
    assert _snapshot().id.startswith("sns_") and len(_snapshot().id) == 4 + 24
    assert _narrative().id.startswith("enm_") and len(_narrative().id) == 4 + 24
    # different platform -> different id even with same source_id
    assert make_post_id("x", "comment:abc123") != make_post_id("youtube", "comment:abc123")


def test_dmk_stance_coercion_reused_from_layer1():
    # we reuse Layer 1's helper, not a reimplementation
    assert _coerce_one("risk", DMK_STANCES, "neutral") == "risk"
    assert _coerce_one("nonsense", DMK_STANCES, "neutral") == "neutral"


def test_social_source_registry_loads_and_validates():
    enabled = sources.load_sources(enabled_only=True)
    ids = {s["id"] for s in enabled}
    assert {"ktv_youtube", "twitter_x", "reddit_tamilnadu"} <= ids
    assert sources.get_source("ktv_youtube")["platform"] == "youtube"
    assert sources.get_source("reddit_tamilnadu")["subreddit"] == "tamilnadu"
