"""Layer 5 — copilot / drafting workflow. Offline tests for the review state machine,
the append-only audit log, draft versioning, RBAC, and the provenance invariant.

No network, no LLM — these exercise the spine (PRD I.6 / I.7) that everything else hangs
on. Run with the default suite:  pytest backend/tests/test_copilot.py
"""
from __future__ import annotations

import sqlite3

import pytest

from backend.layer3_leader.schema import LeaderBrief
from backend.layer5_copilot import seed_from_l3, store, workflow
from backend.layer5_copilot.schema import (
    APPROVED, ARCHIVED, GENERATED, IN_REVIEW, REJECTED, REVISED, TRANSITIONS,
    Citation, Draft, User, make_draft_root_id, make_draft_version_id,
    make_review_event_id,
)


# ---------------- fixtures ----------------

@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    store.init_db(c)
    yield c
    c.close()


ANALYST = User(id="usr_analyst", name="Ana", role="analyst")
APPROVER = User(id="usr_approver", name="Apu", role="approver")


def _make_draft(conn, state=GENERATED) -> Draft:
    root = make_draft_root_id("seed-key")
    d = Draft(id=root, leader_id="mk_stalin", primary_topic="education_policy",
              root_id=root, version=1, body={"speech_ta": "வணக்கம்"}, state=state,
              created_by=ANALYST.id, created_at="2026-06-26T10:00:00+00:00")
    store.upsert_draft(conn, d)
    return d


# ---------------- ids ----------------

def test_version_ids_deterministic_and_v1_is_root():
    root = make_draft_root_id("lbr_x")
    assert root.startswith("drf_")
    assert make_draft_version_id(root, 1) == root           # v1 id == root id
    v2 = make_draft_version_id(root, 2)
    assert v2 != root and make_draft_version_id(root, 2) == v2  # deterministic
    assert make_draft_version_id(root, 3) != v2


def test_draft_roundtrip_preserves_body_and_flags():
    d = _draft = Draft(id="drf_x", leader_id="mk_stalin", root_id="drf_x",
                       body={"speech_ta": "தமிழ்", "talking_points": [{"ta": "அ", "en": "a"}]},
                       ai_assisted=True)
    back = Draft.from_dict(d.to_dict())
    assert back.to_dict() == d.to_dict()
    assert back.body["talking_points"][0]["ta"] == "அ"


# ---------------- state machine ----------------

def test_happy_path_generated_to_approved(conn):
    _make_draft(conn)
    root = make_draft_root_id("seed-key")
    workflow.transition(conn, root, IN_REVIEW, ANALYST)
    d = workflow.transition(conn, root, APPROVED, APPROVER)
    assert d.state == APPROVED
    # audit: one event per transition, oldest first.
    trail = store.audit_trail(conn, root)
    assert [(e.from_state, e.to_state) for e in trail] == [
        (GENERATED, IN_REVIEW), (IN_REVIEW, APPROVED)]
    assert trail[-1].actor == APPROVER.id


def test_illegal_transition_rejected(conn):
    _make_draft(conn)
    root = make_draft_root_id("seed-key")
    # Generated -> Approved is not in the transition table (must pass through InReview).
    with pytest.raises(workflow.WorkflowError) as ei:
        workflow.transition(conn, root, APPROVED, APPROVER)
    assert ei.value.code == "illegal_transition"
    assert store.get_draft(conn, root).state == GENERATED  # unchanged
    assert store.audit_trail(conn, root) == []             # no audit on a failed move


def test_terminal_state_has_no_outbound_transition(conn):
    _make_draft(conn, state=REJECTED)
    root = make_draft_root_id("seed-key")
    with pytest.raises(workflow.WorkflowError) as ei:
        workflow.transition(conn, root, IN_REVIEW, APPROVER)
    assert ei.value.code == "illegal_transition"


def test_transition_table_matches_prd():
    # The exact allowed set (mermaid diagram in PRD I.6).
    assert TRANSITIONS == {
        (GENERATED, IN_REVIEW), (IN_REVIEW, GENERATED), (IN_REVIEW, REVISED),
        (REVISED, IN_REVIEW), (IN_REVIEW, APPROVED), (IN_REVIEW, REJECTED),
        (APPROVED, ARCHIVED),
    }


# ---------------- RBAC ----------------

def test_analyst_cannot_approve_or_reject(conn):
    _make_draft(conn)
    root = make_draft_root_id("seed-key")
    workflow.transition(conn, root, IN_REVIEW, ANALYST)
    with pytest.raises(workflow.WorkflowError) as ei:
        workflow.transition(conn, root, APPROVED, ANALYST)
    assert ei.value.code == "forbidden"
    with pytest.raises(workflow.WorkflowError) as ej:
        workflow.transition(conn, root, REJECTED, ANALYST, reason="no good")
    assert ej.value.code == "forbidden"
    assert store.get_draft(conn, root).state == IN_REVIEW  # still unchanged


def test_reject_requires_reason(conn):
    _make_draft(conn)
    root = make_draft_root_id("seed-key")
    workflow.transition(conn, root, IN_REVIEW, ANALYST)
    with pytest.raises(workflow.WorkflowError) as ei:
        workflow.transition(conn, root, REJECTED, APPROVER, reason="   ")
    assert ei.value.code == "reason_required"
    d = workflow.transition(conn, root, REJECTED, APPROVER, reason="off-message")
    assert d.state == REJECTED
    assert store.audit_trail(conn, root)[-1].reason == "off-message"


# ---------------- provenance invariant (R-GR-1) ----------------

def test_unresolved_flagged_citation_blocks_approval(conn):
    _make_draft(conn)
    root = make_draft_root_id("seed-key")
    workflow.transition(conn, root, IN_REVIEW, ANALYST)
    store.upsert_citation(conn, Citation(
        id="cit_1", draft_id=root, claim_span="TVK scrapped NEET exemption",
        source_type="news", source_ref=None, resolved=False, flagged=True))
    with pytest.raises(workflow.WorkflowError) as ei:
        workflow.transition(conn, root, APPROVED, APPROVER)
    assert ei.value.code == "unresolved_citations"
    # resolve it -> approval now passes.
    store.upsert_citation(conn, Citation(
        id="cit_1", draft_id=root, claim_span="TVK scrapped NEET exemption",
        source_type="news", source_ref="dev_88", resolved=True, flagged=True))
    d = workflow.transition(conn, root, APPROVED, APPROVER)
    assert d.state == APPROVED


# ---------------- versioning (R-CP-4) ----------------

def test_new_version_forks_child_and_records_audit(conn):
    _make_draft(conn)
    root = make_draft_root_id("seed-key")
    workflow.transition(conn, root, IN_REVIEW, ANALYST)
    child = workflow.new_version(conn, root, {"speech_ta": "புதிய வரைவு"}, ANALYST, "redraft")
    assert child.root_id == root and child.version == 2 and child.parent_version_id == root
    assert child.state == REVISED          # parent was InReview -> child is Revised
    assert child.body["speech_ta"] == "புதிய வரைவு"
    # parent body untouched (no silent in-place mutation).
    assert store.get_draft(conn, root).body["speech_ta"] == "வணக்கம்"
    # head is the new version; lineage has both.
    heads = store.head_drafts(conn, leader_id="mk_stalin")
    assert len(heads) == 1 and heads[0].id == child.id
    assert [d.version for d in store.lineage(conn, root)] == [1, 2]
    # the fork is itself an audit event.
    assert store.audit_trail(conn, child.id)[-1].reason == "copilot:redraft"


def test_new_version_from_generated_stays_generated(conn):
    _make_draft(conn)
    root = make_draft_root_id("seed-key")
    child = workflow.new_version(conn, root, {"speech_ta": "x"}, ANALYST, "shorten")
    assert child.state == GENERATED


# ---------------- append-only audit (R-GR-5) ----------------

def test_review_events_are_append_only(conn):
    _make_draft(conn)
    root = make_draft_root_id("seed-key")
    workflow.transition(conn, root, IN_REVIEW, ANALYST)
    with pytest.raises(sqlite3.Error):
        conn.execute("UPDATE review_events SET actor = 'forged' WHERE draft_id = ?", (root,))
    with pytest.raises(sqlite3.Error):
        conn.execute("DELETE FROM review_events WHERE draft_id = ?", (root,))


# ---------------- seed importer ----------------

def test_seed_draft_from_leader_brief_is_generated_v1():
    lb = LeaderBrief(
        id="lbr_abc", brief_id="evt_x", leader_id="mk_stalin", leader_name="M. K. Stalin",
        primary_topic="education_policy", speech_ta="தமிழ்நாடு", speech_en_gloss="Tamil Nadu",
        talking_points=[{"ta": "அ", "en": "a"}], what_not_to_say=["no personal attacks"],
        ideology={"verdict": "aligned"}, status="validated")
    d = seed_from_l3.draft_from_brief(lb)
    assert d.state == GENERATED and d.version == 1 and d.ai_assisted is True
    assert d.source_brief_id == "lbr_abc"
    assert d.id == make_draft_root_id("lbr_abc")        # idempotent root id
    assert d.body["speech_ta"] == "தமிழ்நாடு"
    assert d.body["talking_points"][0]["en"] == "a"


# ---------------- RBAC role helpers ----------------

def test_user_can_approve_matrix():
    assert User(id="1", name="x", role="approver").can_approve
    assert User(id="2", name="y", role="admin").can_approve
    assert not User(id="3", name="z", role="analyst").can_approve
    assert not User(id="4", name="w", role="reviewer").can_approve


def test_auth_registry_maps_legacy_token_to_admin(monkeypatch):
    from backend.api import auth
    monkeypatch.delenv("API_USERS", raising=False)
    monkeypatch.setenv("API_AUTH_TOKEN", "legacy-tok")
    reg = auth._user_registry()
    assert reg["legacy-tok"].role == "admin"


def test_auth_registry_parses_api_users(monkeypatch):
    from backend.api import auth
    monkeypatch.setenv("API_USERS", '{"tok-a": {"name": "Ana", "role": "approver"}}')
    monkeypatch.delenv("API_AUTH_TOKEN", raising=False)
    reg = auth._user_registry()
    assert reg["tok-a"].name == "Ana" and reg["tok-a"].role == "approver"
