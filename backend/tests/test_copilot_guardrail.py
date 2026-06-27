"""Layer 5 Phase 4 — guardrail/citation gate + drafting pipeline.

The LLM and corpus retrieval are mocked. These tests prove the part that matters: the
guardrail writes one citation per flagged claim, only resolves against a REAL retrieved
source_ref (a model can't invent one), leaves the leader's own framing unflagged, and the
resulting unresolved claims actually BLOCK approval through the Workflow Service.
"""
from __future__ import annotations

import sqlite3

import pytest

from backend.layer5_copilot import drafting, guardrail, orchestrator, store, workflow
from backend.layer5_copilot.schema import (
    APPROVED, GENERATED, IN_REVIEW, Draft, User, make_draft_root_id,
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
def draft(conn):
    root = make_draft_root_id("gd-seed")
    d = Draft(id=root, leader_id="mk_stalin", primary_topic="education_policy",
              root_id=root, version=1, state=IN_REVIEW, created_by=ANALYST.id,
              created_at="2026-06-26T10:00:00+00:00",
              body={"speech_en_gloss": "TVK scrapped the NEET exemption. We will defend students."})
    store.upsert_draft(conn, d)
    return d


def _patch_sources(monkeypatch, refs):
    """Make guardrail's candidate sources a fixed set of corpus positions."""
    monkeypatch.setattr(guardrail.retrieval, "positioning",
                        lambda topic, n=6: [{"id": r, "source_ref": r,
                                             "citation_source_type": "corpus",
                                             "position": "supporting position"} for r in refs])
    monkeypatch.setattr(guardrail.retrieval, "current", lambda topic=None, n=6: [])


def _patch_claims(monkeypatch, claims):
    monkeypatch.setattr(guardrail, "generate_json",
                        lambda s, u, c, primary_model=None: ({"claims": claims}, "stub"))


# ---------------- claim classification ----------------

def test_framing_claims_are_not_flagged(conn, draft, monkeypatch):
    _patch_sources(monkeypatch, [])
    _patch_claims(monkeypatch, [{"claim": "We must defend Tamil students.", "type": "framing",
                                 "supported": False, "source_ref": None}])
    summary = guardrail.run_guardrail(conn, draft, "education_policy")
    assert summary == {"claims": 0, "resolved": 0, "unresolved": 0}
    assert store.citations_for(conn, draft.id) == []


def test_unsupported_factual_claim_is_flagged_unresolved(conn, draft, monkeypatch):
    _patch_sources(monkeypatch, [])
    _patch_claims(monkeypatch, [{"claim": "TVK scrapped the NEET exemption.", "type": "factual",
                                 "supported": False, "source_ref": None}])
    summary = guardrail.run_guardrail(conn, draft, "education_policy")
    assert summary == {"claims": 1, "resolved": 0, "unresolved": 1}
    cits = store.citations_for(conn, draft.id)
    assert len(cits) == 1 and cits[0].flagged and not cits[0].resolved


def test_supported_claim_resolves_only_against_real_ref(conn, draft, monkeypatch):
    _patch_sources(monkeypatch, ["pos_real"])
    _patch_claims(monkeypatch, [
        {"claim": "DMK secured NEET exemption push.", "type": "factual",
         "supported": True, "source_ref": "pos_real"},          # valid -> resolved
        {"claim": "Crowd of one million attended.", "type": "factual",
         "supported": True, "source_ref": "pos_HALLUCINATED"},   # invented ref -> unresolved
    ])
    summary = guardrail.run_guardrail(conn, draft, "education_policy")
    assert summary == {"claims": 2, "resolved": 1, "unresolved": 1}
    by_resolved = {c.resolved for c in store.citations_for(conn, draft.id)}
    assert by_resolved == {True, False}


def test_guardrail_is_idempotent(conn, draft, monkeypatch):
    _patch_sources(monkeypatch, ["pos_real"])
    _patch_claims(monkeypatch, [{"claim": "X happened.", "type": "factual",
                                 "supported": False, "source_ref": None}])
    guardrail.run_guardrail(conn, draft, "education_policy")
    guardrail.run_guardrail(conn, draft, "education_policy")  # re-run
    assert len(store.citations_for(conn, draft.id)) == 1  # replaced, not duplicated


def test_reclassifying_to_framing_clears_and_commits_citations(tmp_path, monkeypatch):
    """Regression: a re-run that produces NO citations (all framing) must still COMMIT the
    clear of prior flagged claims — otherwise a stale claim keeps blocking approval across
    request-scoped connections."""
    dbfile = tmp_path / "copilot.db"
    monkeypatch.setattr(store, "db_path", lambda: dbfile)
    c1 = store.connect(); store.init_db(c1)
    root = make_draft_root_id("clr")
    d = Draft(id=root, leader_id="mk_stalin", primary_topic="education_policy", root_id=root,
              version=1, state=GENERATED, body={"speech_en_gloss": "A flagged fact."})
    store.upsert_draft(c1, d)

    _patch_sources(monkeypatch, [])
    _patch_claims(monkeypatch, [{"claim": "A flagged fact.", "type": "factual",
                                 "supported": False, "source_ref": None}])
    guardrail.run_guardrail(c1, d, "education_policy")
    assert len(store.citations_for(c1, root)) == 1
    # re-run with framing-only -> writes nothing, but must commit the clear.
    _patch_claims(monkeypatch, [{"claim": "A flagged fact.", "type": "framing",
                                 "supported": False, "source_ref": None}])
    guardrail.run_guardrail(c1, d, "education_policy")
    c1.close()
    # a SEPARATE connection must see zero citations (proves the delete was committed).
    c2 = store.connect()
    assert store.has_unresolved_flagged_claims(c2, root) is False
    assert store.citations_for(c2, root) == []
    c2.close()


# ---------------- gate integration ----------------

def test_unresolved_claim_blocks_approval_then_unblocks(conn, draft, monkeypatch):
    _patch_sources(monkeypatch, ["pos_real"])
    _patch_claims(monkeypatch, [{"claim": "Unsourced fact.", "type": "factual",
                                 "supported": False, "source_ref": None}])
    guardrail.run_guardrail(conn, draft, "education_policy")
    with pytest.raises(workflow.WorkflowError) as ei:
        workflow.transition(conn, draft.id, APPROVED, APPROVER)
    assert ei.value.code == "unresolved_citations"

    # reviewer sources the claim -> approval now passes.
    _patch_claims(monkeypatch, [{"claim": "Unsourced fact.", "type": "factual",
                                 "supported": True, "source_ref": "pos_real"}])
    guardrail.run_guardrail(conn, draft, "education_policy")
    assert workflow.transition(conn, draft.id, APPROVED, APPROVER).state == APPROVED


def test_cite_sources_action_returns_citations(conn, draft, monkeypatch):
    _patch_sources(monkeypatch, [])
    _patch_claims(monkeypatch, [{"claim": "Unsourced fact.", "type": "factual",
                                 "supported": False, "source_ref": None}])
    res = orchestrator.act(conn, "cite_sources", {"draft_id": draft.id}, ANALYST)
    assert res["kind"] == "citations"
    assert res["summary"]["unresolved"] == 1
    assert len(res["citations"]) == 1


# ---------------- full pipeline ----------------

def test_generate_draft_pipeline_creates_v1_with_citations(conn, monkeypatch):
    # stub retrieval (research) and both stage LLM calls.
    monkeypatch.setattr(drafting.retrieval, "research",
                        lambda leader_id, topic, n=5: {"voice": [], "positioning": [], "current": []})
    monkeypatch.setattr(drafting, "generate_json",
                        lambda s, u, c, primary_model=None: (
                            {"thesis": "t", "points": ["p"], "speech_ta": "வரைவு",
                             "speech_en_gloss": "Draft body."}, "stub"))
    _patch_sources(monkeypatch, [])
    _patch_claims(monkeypatch, [{"claim": "Draft body.", "type": "framing",
                                 "supported": False, "source_ref": None}])

    d = orchestrator.generate(conn, "mk_stalin", "education_policy", ANALYST)
    assert d["kind"] == "version"
    v = d["version"]
    assert v["state"] == GENERATED and v["version"] == 1 and v["ai_assisted"] is True
    assert v["body"]["speech_ta"] == "வரைவு"
    # an initial creation audit event exists.
    assert store.audit_trail(conn, v["id"])[0].to_state == GENERATED
