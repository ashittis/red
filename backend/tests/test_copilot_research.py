"""Layer 5 Phase 6 — deep-research brief, Parliament fact-check gate, analytics.

LLM + retrieval mocked. Proves: a research brief is a reviewable Draft (type=research_brief)
with citations; a Parliament draft is BLOCKED until that brief is Approved (R-GR-4); and the
I.8 analytics compute from the audit/citation tables.
"""
from __future__ import annotations

import sqlite3

import pytest

from backend.layer5_copilot import analytics, drafting, guardrail, orchestrator, store, workflow
from backend.layer5_copilot.schema import (
    APPROVED, GENERATED, IN_REVIEW, Citation, Draft, ReviewEvent, User, make_draft_root_id,
)


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    store.init_db(c)
    yield c
    c.close()


ANALYST = User(id="usr_analyst", name="Ana", role="analyst")
APPROVER = User(id="usr_approver", name="Apu", role="approver")


@pytest.fixture()
def offline(monkeypatch):
    monkeypatch.setattr(drafting.retrieval, "research",
                        lambda leader_id, topic, n=5: {"voice": [], "positioning": [], "current": []})
    monkeypatch.setattr(drafting, "generate_json",
                        lambda s, u, c, primary_model=None: (
                            {"history": "h", "key_facts": ["k"], "prior_positions": ["p"],
                             "opposition_framing": "o", "speech_ta": "வரைவு",
                             "speech_en_gloss": "Body."}, "stub"))
    monkeypatch.setattr(guardrail, "_candidate_sources", lambda topic, n=6: [])
    monkeypatch.setattr(guardrail, "generate_json",
                        lambda s, u, c, primary_model=None: ({"claims": []}, "stub"))


# ---------------- research brief ----------------

def test_research_brief_is_reviewable_draft(conn, offline):
    res = orchestrator.generate_research(conn, "mk_stalin", "education_policy", ANALYST)
    v = res["version"]
    assert v["type"] == "research_brief" and v["state"] == GENERATED
    assert v["body"]["key_facts"] == ["k"]
    # it moves through the same review machine.
    workflow.transition(conn, v["id"], IN_REVIEW, ANALYST)
    assert workflow.transition(conn, v["id"], APPROVED, APPROVER).state == APPROVED


# ---------------- parliament fact-check gate ----------------

def test_parliament_blocked_until_brief_approved(conn, offline):
    brief = orchestrator.generate_research(conn, "mk_stalin", "education_policy", ANALYST)["version"]
    # not approved yet -> gate blocks.
    with pytest.raises(orchestrator.OrchestratorError) as ei:
        orchestrator.generate_parliament(conn, brief["id"], ANALYST)
    assert ei.value.code == "brief_not_approved"

    workflow.transition(conn, brief["id"], IN_REVIEW, ANALYST)
    workflow.transition(conn, brief["id"], APPROVED, APPROVER)
    res = orchestrator.generate_parliament(conn, brief["id"], ANALYST)
    v = res["version"]
    assert v["type"] == "speech" and v["source_brief_id"] == brief["id"]
    assert v["body"]["speech_ta"] == "வரைவு"


def test_parliament_rejects_non_brief(conn, offline):
    d = orchestrator.generate(conn, "mk_stalin", "education_policy", ANALYST)["version"]  # a speech
    with pytest.raises(orchestrator.OrchestratorError) as ei:
        orchestrator.generate_parliament(conn, d["id"], ANALYST)
    assert ei.value.code == "brief_not_approved"  # "not a research brief"


# ---------------- analytics ----------------

def _seed_draft(conn, key, state, created="2026-06-26T10:00:00+00:00"):
    root = make_draft_root_id(key)
    store.upsert_draft(conn, Draft(id=root, leader_id="mk_stalin", primary_topic="t",
                                   root_id=root, version=1, state=state, created_at=created))
    return root


def test_analytics_rates_and_counts(conn):
    # one approved lineage with a full audit trail, one stuck in review.
    a = _seed_draft(conn, "a", GENERATED)
    store.append_review_event(conn, ReviewEvent(
        id="rev_a1", draft_id=a, from_state=None, to_state="Generated",
        actor=ANALYST.id, at="2026-06-26T10:00:00+00:00"))
    store.append_review_event(conn, ReviewEvent(
        id="rev_a2", draft_id=a, from_state="InReview", to_state="Approved",
        actor=APPROVER.id, at="2026-06-26T12:00:00+00:00"))
    store.set_state(conn, a, APPROVED)
    _seed_draft(conn, "b", IN_REVIEW)
    # a sourcing example: one resolved, one unresolved flagged claim.
    store.upsert_citation(conn, Citation(id="c1", draft_id=a, claim_span="x", resolved=True, flagged=True))
    store.upsert_citation(conn, Citation(id="c2", draft_id=a, claim_span="y", resolved=False, flagged=True))

    m = analytics.compute(conn)
    assert m["total_drafts"] == 2
    assert m["by_state"] == {APPROVED: 1, IN_REVIEW: 1}
    assert m["approved_rate"] == 0.5
    assert m["median_research_to_approved_hours"] == 2.0
    assert m["claims_flagged"] == 2 and m["claims_resolved"] == 1
    assert m["sourcing_rate"] == 0.5


def test_analytics_empty_is_safe(conn):
    m = analytics.compute(conn)
    assert m["total_drafts"] == 0 and m["approved_rate"] is None and m["sourcing_rate"] is None
