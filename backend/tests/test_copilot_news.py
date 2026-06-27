"""Layer 5 Phase 5 — News workflow seed + Projection-driven generation.

L1/L2 stores are real in-memory SQLite (no network); the LLM/retrieval in the generation
path are mocked. Tests prove Issues+Developments seed correctly from upstream layers and
that a generated draft INHERITS its projection (issue_id + projection_id).
"""
from __future__ import annotations

import sqlite3

import pytest

from backend.layer1_ingestion import store as l1_store
from backend.layer1_ingestion.schema import IngestedArticle
from backend.layer2_narrative import store as l2_store
from backend.layer2_narrative.schema import NarrativeBrief
from backend.layer5_copilot import drafting, guardrail, orchestrator, seed_news, store
from backend.layer5_copilot.schema import Issue, Projection, User, make_issue_id, make_projection_id


def _mem(init):
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    init(c)
    return c


ANALYST = User(id="usr_analyst", name="Ana", role="analyst")


@pytest.fixture()
def copilot_conn():
    c = _mem(store.init_db)
    yield c
    c.close()


@pytest.fixture()
def file_stores(tmp_path, monkeypatch):
    """Point all three stores at temp-file dbs so import_news's own connect/close lifecycle
    works across calls (idempotency)."""
    monkeypatch.setattr(l1_store, "db_path", lambda: tmp_path / "ingested.db")
    monkeypatch.setattr(l2_store, "db_path", lambda: tmp_path / "narratives.db")
    monkeypatch.setattr(store, "db_path", lambda: tmp_path / "copilot.db")
    l1 = l1_store.connect(); l1_store.init_db(l1)
    l2 = l2_store.connect(); l2_store.init_db(l2)
    yield l1, l2
    l1.close(); l2.close()


# ---------------- news seed ----------------

def test_import_news_builds_issues_and_developments(file_stores):
    l1, l2 = file_stores
    l1_store.upsert(l1, IngestedArticle(
        id="art_1", source_id="hindu", source_name="The Hindu TN", source_type="media",
        title="TVK signals NEET rollback", raw_text="...", raw_language="en",
        content_hash="h", fetched_at="2026-06-26T09:00:00+00:00", url="https://x/1",
        published_at="2026-06-26T08:00:00+00:00", status="ready",
        topic_tags=["education_policy"], dmk_framing="Defend students."))
    l2_store.upsert(l2, NarrativeBrief(
        id="evt_1", primary_topic="education_policy", article_ids=["art_1"],
        topics=["education_policy"], significance="TVK threatens the NEET exemption.",
        status="validated"))

    summary = seed_news.import_news()
    assert summary["issues"] == 1 and summary["developments"] == 1

    conn = store.connect()
    issues = store.list_issues(conn)
    assert len(issues) == 1 and issues[0].id == make_issue_id("education_policy")
    assert issues[0].summary == "TVK threatens the NEET exemption."
    devs = store.list_developments(conn, issue_id=issues[0].id)
    assert len(devs) == 1 and devs[0].publisher == "The Hindu TN"
    conn.close()


def test_import_news_is_idempotent(file_stores):
    _, l2 = file_stores
    l2_store.upsert(l2, NarrativeBrief(id="evt_1", primary_topic="federalism",
                    article_ids=[], topics=["federalism"], status="validated"))
    seed_news.import_news()
    seed_news.import_news()  # re-run
    conn = store.connect()
    assert len(store.list_issues(conn)) == 1
    conn.close()


# ---------------- projection-driven generation ----------------

def test_generate_inherits_projection(copilot_conn, monkeypatch):
    monkeypatch.setattr(drafting.retrieval, "research",
                        lambda leader_id, topic, n=5: {"voice": [], "positioning": [], "current": []})
    monkeypatch.setattr(drafting, "generate_json",
                        lambda s, u, c, primary_model=None: ({"speech_ta": "வரைவு", "speech_en_gloss": "x."}, "stub"))
    monkeypatch.setattr(guardrail, "_candidate_sources", lambda topic, n=6: [])
    monkeypatch.setattr(guardrail, "generate_json",
                        lambda s, u, c, primary_model=None: ({"claims": []}, "stub"))

    iid = make_issue_id("education_policy")
    store.upsert_issue(copilot_conn, Issue(id=iid, title="education_policy", created_at="2026-06-26T10:00:00+00:00"))
    proj = Projection(id=make_projection_id(iid, "mk_stalin"), issue_id=iid, leader_id="mk_stalin",
                      stance="defend students", tone="defiant", humor_level=0.2)
    store.upsert_projection(copilot_conn, proj)

    res = orchestrator.generate(copilot_conn, "mk_stalin", "education_policy", ANALYST, projection=proj)
    v = res["version"]
    assert v["projection_id"] == proj.id
    assert v["issue_id"] == iid
