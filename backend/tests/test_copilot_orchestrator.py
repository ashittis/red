"""Layer 5 Phase 2 — Copilot Orchestrator + minimal Drafting Service.

The LLM is mocked (no network): `generate_json` is monkeypatched, so these test the
control flow that matters — mutating actions create a new Draft version through the
Workflow Service (R-CP-4), read actions don't, and no action ever touches the approval
gate (R-CP-5).
"""
from __future__ import annotations

import sqlite3

import pytest

from backend.layer5_copilot import drafting, guardrail, orchestrator, store
from backend.layer5_copilot.schema import GENERATED, Draft, User, make_draft_root_id


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    store.init_db(c)
    yield c
    c.close()


ANALYST = User(id="usr_analyst", name="Ana", role="analyst")


@pytest.fixture()
def draft(conn):
    root = make_draft_root_id("orch-seed")
    d = Draft(id=root, leader_id="mk_stalin", primary_topic="education_policy",
              root_id=root, version=1, state=GENERATED, created_by=ANALYST.id,
              created_at="2026-06-26T10:00:00+00:00",
              body={"speech_ta": "வணக்கம்", "speech_en_gloss": "Greetings",
                    "talking_points": [{"ta": "அ", "en": "a"}], "what_not_to_say": ["x"]})
    store.upsert_draft(conn, d)
    return d


@pytest.fixture()
def fake_llm(monkeypatch):
    """Replace generate_json with a deterministic stub that echoes a rewritten speech, and
    keep the guardrail path (cite_sources) fully offline too — no LLM, no ChromaDB."""
    def _stub(system, user, cfg, primary_model=None):
        if '"summary"' in user:
            return {"summary": "A short education-rights speech."}, "stub-model"
        if '"claims"' in user:
            return {"claims": []}, "stub-model"
        return ({"speech_ta": "மறுவரைவு", "speech_en_gloss": "Redrafted",
                 "talking_points": [{"ta": "ஆ", "en": "b"}],
                 "what_not_to_say": ["y"]}, "stub-model")
    monkeypatch.setattr(drafting, "generate_json", _stub)
    monkeypatch.setattr(guardrail, "generate_json", _stub)
    monkeypatch.setattr(guardrail, "_candidate_sources", lambda topic, n=6: [])


# ---------------- mutating actions -> new version ----------------

def test_mutating_action_creates_new_version(conn, draft, fake_llm):
    res = orchestrator.act(conn, "redraft", {"draft_id": draft.id}, ANALYST)
    assert res["kind"] == "version"
    v = res["version"]
    assert v["version"] == 2 and v["parent_version_id"] == draft.id
    assert v["body"]["speech_ta"] == "மறுவரைவு"
    assert v["body"]["last_action"] == "redraft"
    # original untouched (no in-place mutation) and lineage now has 2 versions.
    assert store.get_draft(conn, draft.id).body["speech_ta"] == "வணக்கம்"
    assert [d.version for d in store.lineage(conn, draft.id)] == [1, 2]
    # the fork is recorded in the audit trail.
    assert store.audit_trail(conn, v["id"])[-1].reason == "copilot:redraft"


def test_change_tone_passes_params(conn, draft, monkeypatch):
    seen = {}
    def _stub(system, user, cfg, primary_model=None):
        seen["user"] = user
        return {"speech_ta": "x", "speech_en_gloss": "x"}, "stub-model"
    monkeypatch.setattr(drafting, "generate_json", _stub)
    orchestrator.act(conn, "change_tone", {"draft_id": draft.id}, ANALYST,
                     params={"tone": "defiant"})
    assert "defiant" in seen["user"]


# ---------------- read actions -> text, no version ----------------

def test_summarize_returns_text_without_versioning(conn, draft, fake_llm):
    res = orchestrator.act(conn, "summarize", {"draft_id": draft.id}, ANALYST)
    assert res["kind"] == "text"
    assert "education" in res["text"].lower()
    assert [d.version for d in store.lineage(conn, draft.id)] == [1]  # no new version


# ---------------- error handling ----------------

def test_unknown_action_rejected(conn, draft, fake_llm):
    with pytest.raises(orchestrator.OrchestratorError) as ei:
        orchestrator.act(conn, "nuke", {"draft_id": draft.id}, ANALYST)
    assert ei.value.code == "unknown_action"


def test_missing_draft_context_rejected(conn, fake_llm):
    with pytest.raises(orchestrator.OrchestratorError) as ei:
        orchestrator.act(conn, "redraft", {}, ANALYST)
    assert ei.value.code == "missing_context"


def test_draft_not_found_rejected(conn, fake_llm):
    with pytest.raises(orchestrator.OrchestratorError) as ei:
        orchestrator.act(conn, "redraft", {"draft_id": "drf_nope"}, ANALYST)
    assert ei.value.code == "not_found"


def test_generation_failure_maps_to_error(conn, draft, monkeypatch):
    def _boom(*a, **k):
        raise RuntimeError("all models failed")
    monkeypatch.setattr(drafting, "generate_json", _boom)
    with pytest.raises(orchestrator.OrchestratorError) as ei:
        orchestrator.act(conn, "redraft", {"draft_id": draft.id}, ANALYST)
    assert ei.value.code == "generation_failed"


def test_no_action_can_approve(conn, draft, fake_llm):
    # R-CP-5: every action keeps the draft out of Approved. Run all actions; state never
    # advances past the review machine on its own.
    for action in orchestrator.available_actions():
        orchestrator.act(conn, action, {"draft_id": draft.id}, ANALYST)
    for d in store.lineage(conn, draft.id):
        assert d.state != "Approved"
