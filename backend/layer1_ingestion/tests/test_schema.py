"""Offline unit tests — schema round-trip, deterministic ids, closed-vocab
coercion, topic normalization, and the source registry. No network."""
from __future__ import annotations

from backend.common.vocab import POLICY_AREAS
from backend.layer0_ideology.topics import normalize_topic
from backend.layer1_ingestion import sources
from backend.layer1_ingestion.schema import (
    DMK_STANCES, OPPOSITION_ENTITIES,
    IngestedArticle, _coerce_one, _coerce_to_vocab,
    canonical_url, content_hash, make_article_id,
)


def _sample() -> IngestedArticle:
    return IngestedArticle(
        id=make_article_id("https://x.test/a"), source_id="dinamani",
        source_name="Dinamani", source_type="media", title="Title",
        raw_text="body text", raw_language="ta",
        content_hash=content_hash("Title", "body text"),
        fetched_at="2026-06-23T00:00:00+00:00", url="https://x.test/a",
        policy_areas=["education"], topic_tags=["education_policy"],
        opposition_beneficiary=["BJP"], ideology={"verdict": "aligned"},
    )


def test_roundtrip_preserves_fields():
    art = _sample()
    art.dmk_relevance_score = 0.7
    back = IngestedArticle.from_dict(art.to_dict())
    assert back.to_dict() == art.to_dict()
    assert back.policy_areas == ["education"]
    assert back.ideology == {"verdict": "aligned"}


def test_make_article_id_deterministic_and_canonical():
    a = make_article_id("https://Site.com/Story/")
    b = make_article_id("https://site.com/Story")  # case + trailing slash normalized
    assert a == b
    assert a.startswith("art_") and len(a) == 4 + 24


def test_canonical_url_strips_query_and_fragment():
    assert canonical_url("https://s.com/p?utm=1#x") == "https://s.com/p"


def test_content_hash_changes_with_content():
    assert content_hash("t", "a") != content_hash("t", "b")
    assert content_hash("t", "a") == content_hash("t", "a")


def test_coerce_to_vocab_drops_invented_tags():
    out = _coerce_to_vocab(["education", "made_up_tag", "caste"], POLICY_AREAS, "policy_area")
    assert out == ["education", "caste"]
    assert _coerce_to_vocab("not a list", POLICY_AREAS, "x") == []


def test_coerce_one_falls_back_on_offlist():
    assert _coerce_one("risk", DMK_STANCES, "neutral") == "risk"
    assert _coerce_one("nonsense", DMK_STANCES, "neutral") == "neutral"
    assert "TVK" in OPPOSITION_ENTITIES  # 2026 opposition entity present


def test_topic_normalization_maps_aliases():
    # 'neet_exemption' is an alias of education_policy in topics.yaml
    topic, matched = normalize_topic("neet exemption")
    assert matched and topic == "education_policy"
    _, unmatched = normalize_topic("zzz_not_a_real_topic")
    assert unmatched is False


def test_source_registry_loads_and_validates():
    enabled = sources.load_sources(enabled_only=True)
    assert any(s["id"] == "the_hindu_tn" for s in enabled)
    # social sources are deferred (disabled)
    all_ids = {s["id"] for s in sources.load_sources(enabled_only=False)}
    assert {"twitter_x", "ktv_youtube"} <= all_ids
    assert sources.get_source("dinamani")["language"] == "ta"
