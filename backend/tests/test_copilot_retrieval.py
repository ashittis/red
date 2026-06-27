"""Layer 5 Phase 3 — three-mode Retrieval Service.

ChromaDB + embeddings are mocked (no network): `_query_corpus` is monkeypatched so we test
the part that's ours — the source-type filters each mode applies, the citation shaping on
positioning, and the VoiceProfile builder. `current` runs against a real in-memory Layer 1
SQLite db (no embeddings needed there).
"""
from __future__ import annotations

import sqlite3

import pytest

from backend.layer1_ingestion import store as l1_store
from backend.layer1_ingestion.schema import IngestedArticle
from backend.layer5_copilot import retrieval, store
from backend.layer5_copilot.schema import make_voice_profile_id


@pytest.fixture()
def copilot_conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    store.init_db(c)
    yield c
    c.close()


@pytest.fixture()
def capture_corpus(monkeypatch):
    """Replace _query_corpus with a stub that records the `where` filter and returns a
    canned hit, so we can assert each mode filters the corpus correctly."""
    calls = {}
    def _stub(query_text, n_results, where=None):
        calls["query"] = query_text
        calls["where"] = where
        calls["n"] = n_results
        return [{
            "id": "pos_1", "distance": 0.1, "topic": "education_policy",
            "position": "Defend the right to education", "strength": "core",
            "source_type": "manifesto", "source_title": "DMK Manifesto 2026",
            "source_authority": 1.0, "speaker": None, "year": 2026,
        }]
    monkeypatch.setattr(retrieval, "_query_corpus", _stub)
    return calls


# ---------------- voice mode ----------------

def test_voice_filters_to_stylistic_source_types(capture_corpus):
    hits = retrieval.voice("mk_stalin", n=3)
    assert capture_corpus["where"] == {"source_type": {"$in": retrieval.VOICE_SOURCE_TYPES}}
    assert hits and hits[0]["mode"] == "voice"


def test_voice_seeds_query_from_profile(capture_corpus):
    retrieval.voice("mk_stalin")
    # the seed should mention the leader (name resolved from the profile, else the id).
    assert "stalin" in capture_corpus["query"].lower()


# ---------------- positioning mode ----------------

def test_positioning_filters_and_shapes_citation(capture_corpus):
    hits = retrieval.positioning("education_policy", n=4)
    assert capture_corpus["where"] == {"source_type": {"$in": retrieval.POSITIONING_SOURCE_TYPES}}
    h = hits[0]
    assert h["mode"] == "positioning"
    assert h["source_ref"] == "pos_1" and h["citation_source_type"] == "corpus"


# ---------------- current mode (real L1 sqlite, no network) ----------------

def _ready_article(topic: str) -> IngestedArticle:
    return IngestedArticle(
        id="art_1", source_id="hindu_tn", source_name="The Hindu TN", source_type="media",
        title="TVK signals NEET-exemption rollback", raw_text="...", raw_language="en",
        content_hash="h", fetched_at="2026-06-26T09:00:00+00:00",
        url="https://example.com/x", published_at="2026-06-26T08:00:00+00:00",
        status="ready", topic_tags=[topic], dmk_stance="opportunity",
        dmk_framing="Defend Tamil Nadu's students.",
    )


def test_current_reads_news_and_filters_by_topic():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    l1_store.init_db(conn)
    l1_store.upsert(conn, _ready_article("education_policy"))

    hit = retrieval.current(topic="education_policy", conn=conn)
    assert len(hit) == 1
    assert hit[0]["mode"] == "current" and hit[0]["citation_source_type"] == "news"
    assert hit[0]["dmk_stance"] == "opportunity"
    # a different topic filters it out.
    assert retrieval.current(topic="agriculture", conn=conn) == []
    conn.close()


# ---------------- voice profile builder ----------------

def test_build_voice_profile_persists_with_exemplars(copilot_conn, capture_corpus):
    vp = retrieval.build_voice_profile(copilot_conn, "mk_stalin", n=5)
    assert vp.id == make_voice_profile_id("mk_stalin")
    assert vp.corpus_doc_ids == ["pos_1"]
    assert "signature_phrases" in vp.style_features
    assert vp.style_features["exemplars"][0]["id"] == "pos_1"
    assert vp.last_built is not None
    # persisted: a fresh read returns the same row.
    row = copilot_conn.execute(
        "SELECT leader_id FROM voice_profiles WHERE id = ?", (vp.id,)).fetchone()
    assert row["leader_id"] == "mk_stalin"
