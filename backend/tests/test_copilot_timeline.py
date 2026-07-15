"""Issue Intelligence (#5 Narrative Tracking + #6 Intelligence Timeline).

Upstream L2/L4 reads are mocked; the L5 copilot store is real in-memory. Tests prove the
timeline merges the four dated sources and sorts them, that social signals are clearly
read-only and can be excluded, that story_context surfaces prior frames + this leader's
prior approved positions, and that drafting actually INJECTS the story (the moat play).
"""
from __future__ import annotations

import sqlite3

import pytest

from backend.layer2_narrative.schema import NarrativeBrief
from backend.layer4_social.schema import EmergingNarrative
from backend.layer5_copilot import drafting, guardrail, store, timeline
from backend.layer5_copilot.schema import (
    APPROVED, GENERATED, Development, Draft, Issue, make_issue_id,
)


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    store.init_db(c)
    yield c
    c.close()


def _mock_upstream(monkeypatch, briefs=(), spikes=()):
    for mod in (timeline.l2_store, timeline.l4_store):
        monkeypatch.setattr(mod, "connect", lambda: sqlite3.connect(":memory:"))
        monkeypatch.setattr(mod, "init_db", lambda c: None)
    monkeypatch.setattr(timeline.l2_store, "load_briefs", lambda c, topic=None: list(briefs))
    monkeypatch.setattr(timeline.l4_store, "load_narratives", lambda c, topic=None: list(spikes))


def _seed_issue(conn, topic="education_policy"):
    iid = make_issue_id(topic)
    store.upsert_issue(conn, Issue(id=iid, title=topic, created_at="2026-06-20T00:00:00+00:00"))
    return iid


# ---------------- timeline assembly ----------------

def test_timeline_merges_all_sources_sorted_newest_first(conn, monkeypatch):
    iid = _seed_issue(conn)
    store.upsert_development(conn, Development(
        id="dev_1", title="TVK signals NEET rollback", issue_ids=[iid],
        publisher="The Hindu", published_at="2026-06-22T08:00:00+00:00", body="Defend students."))
    store.upsert_draft(conn, Draft(
        id="drf_1", leader_id="mk_stalin", primary_topic="education_policy", root_id="drf_1",
        version=1, issue_id=iid, state=GENERATED, created_at="2026-06-25T00:00:00+00:00",
        body={"positioning": "lead on federal angle"}))
    _mock_upstream(
        monkeypatch,
        briefs=[NarrativeBrief(id="evt_1", primary_topic="education_policy", article_ids=[],
                              topics=["education_policy"], recommended_frame={"en": "Defend the right to education"},
                              created_at="2026-06-23T00:00:00+00:00", status="validated")],
        spikes=[EmergingNarrative(id="enm_1", topic="education_policy", detected_at="2026-06-24T00:00:00+00:00",
                                  description="NEET anger spiking", volume_multiplier=3.1, related_brief_id=None)])

    tl = timeline.assemble(conn, iid)
    kinds = [e["kind"] for e in tl["entries"]]
    assert tl["counts"] == {"development": 1, "brief": 1, "draft": 1, "social_signal": 1}
    # newest first: draft(25) > social(24) > brief(23) > development(22)
    assert kinds == ["draft", "social_signal", "brief", "development"]


def test_social_signals_are_read_only_and_optional(conn, monkeypatch):
    iid = _seed_issue(conn)
    _mock_upstream(monkeypatch, spikes=[EmergingNarrative(
        id="enm_1", topic="education_policy", detected_at="2026-06-24T00:00:00+00:00",
        description="spike", volume_multiplier=2.5)])
    with_social = timeline.assemble(conn, iid)
    sig = [e for e in with_social["entries"] if e["kind"] == "social_signal"][0]
    assert sig["meta"]["read_only"] is True
    # excluded when social=False
    without = timeline.assemble(conn, iid, include_social=False)
    assert all(e["kind"] != "social_signal" for e in without["entries"])


def test_timeline_unknown_issue_is_none(conn, monkeypatch):
    _mock_upstream(monkeypatch)
    assert timeline.assemble(conn, "iss_nope") is None


def test_timeline_survives_missing_social_store(conn, monkeypatch):
    iid = _seed_issue(conn)
    monkeypatch.setattr(timeline.l2_store, "connect", lambda: sqlite3.connect(":memory:"))
    monkeypatch.setattr(timeline.l2_store, "init_db", lambda c: None)
    monkeypatch.setattr(timeline.l2_store, "load_briefs", lambda c, topic=None: [])
    def _boom():
        raise RuntimeError("social.db missing")
    monkeypatch.setattr(timeline.l4_store, "connect", _boom)
    tl = timeline.assemble(conn, iid)  # must not raise
    assert tl["counts"].get("social_signal", 0) == 0


# ---------------- story context ----------------

def test_story_context_surfaces_prior_frames_and_positions(conn, monkeypatch):
    _mock_upstream(monkeypatch, briefs=[NarrativeBrief(
        id="evt_1", primary_topic="education_policy", article_ids=[], topics=["education_policy"],
        recommended_frame={"en": "Defend the right to education"}, created_at="2026-06-23T00:00:00+00:00")])
    # an approved prior draft by this leader on the topic.
    store.upsert_draft(conn, Draft(
        id="drf_prior", leader_id="mk_stalin", primary_topic="education_policy", root_id="drf_prior",
        version=1, state=APPROVED, created_at="2026-06-10T00:00:00+00:00",
        body={"positioning": "NEET is a federal overreach"}))
    ctx = timeline.story_context(conn, "mk_stalin", "education_policy")
    assert ctx["prior_frames"] == ["Defend the right to education"]
    assert ctx["prior_positions"] == ["NEET is a federal overreach"]
    rendered = timeline.format_story(ctx)
    assert "prior frame" in rendered and "federal overreach" in rendered


def test_format_story_empty_when_no_history():
    assert timeline.format_story({"prior_frames": [], "prior_positions": []}) == ""


# ---------------- drafting injects the story (the moat compounding) ----------------

def test_generate_draft_injects_story_into_prompts(conn, monkeypatch):
    seen = {"prompts": []}
    def _capture(system, user, cfg, primary_model=None):
        seen["prompts"].append(user)
        return {"thesis": "t", "points": ["p"], "speech_ta": "வரைவு", "speech_en_gloss": "x."}, "stub"
    monkeypatch.setattr(drafting.retrieval, "research",
                        lambda leader_id, topic, n=5: {"voice": [], "positioning": [], "current": []})
    monkeypatch.setattr(drafting, "generate_json", _capture)
    monkeypatch.setattr(drafting.timeline, "story_context",
                        lambda conn, leader_id, topic, n=3: {"prior_frames": ["FRAME_X"], "prior_positions": []})
    monkeypatch.setattr(guardrail, "_candidate_sources", lambda topic, n=6: [])
    monkeypatch.setattr(guardrail, "generate_json", lambda s, u, c, primary_model=None: ({"claims": []}, "stub"))

    from backend.layer5_copilot.schema import User
    drafting.generate_draft(conn, "mk_stalin", "education_policy", User(id="u", name="U", role="analyst"))
    # the outline and expand prompts both carry the story-so-far frame.
    assert any("FRAME_X" in p for p in seen["prompts"])
    assert any("story so far" in p.lower() for p in seen["prompts"])
