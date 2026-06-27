"""Layer 3 leader engine — offline schema/profile/routing tests + an integration
speech test.

The integration test (real GPT-4o + Layer 0 corpus) is marked `integration` and
skipped by the default `pytest` run (pytest.ini: addopts = -m "not integration").
Run it explicitly:  pytest backend/tests/test_leader.py -m integration
"""
from __future__ import annotations

import pytest

from backend.layer2_narrative.schema import NarrativeBrief
from backend.layer3_leader.leader_engine import (
    _normalize_str_list, _normalize_talking_points, _salvage_json_object,
    generate_leader_brief,
)
from backend.layer3_leader.profiles import (
    get_profile, list_profiles, route_brief_to_leaders, route_score,
)
from backend.layer3_leader.schema import LeaderBrief, LeaderProfile, make_leader_brief_id


# ---------------- ids ----------------

def test_make_leader_brief_id_deterministic_and_leader_specific():
    a = make_leader_brief_id("evt_x", "mk_stalin")
    b = make_leader_brief_id("evt_x", "mk_stalin")
    assert a == b and a.startswith("lbr_") and len(a) == 4 + 24
    assert make_leader_brief_id("evt_x", "udhayanidhi_stalin") != a
    assert make_leader_brief_id("evt_y", "mk_stalin") != a


# ---------------- schema roundtrip ----------------

def test_leader_brief_roundtrip_preserves_nested_fields():
    lb = LeaderBrief(
        id="lbr_x", brief_id="evt_x", leader_id="mk_stalin", leader_name="M. K. Stalin",
        primary_topic="education_policy", topics=["education_policy"],
        policy_areas=["education"], opposition_beneficiary=["TVK"],
        positioning="lead with federal angle",
        speech_ta="தமிழ்நாட்டின் கல்வி உரிமை", speech_en_gloss="Tamil Nadu's right to education",
        talking_points=[{"ta": "முதல் புள்ளி", "en": "first point"}],
        what_not_to_say=["don't attack Vijay personally"],
        ideology={"verdict": "aligned", "confidence": 0.9}, status="validated",
    )
    back = LeaderBrief.from_dict(lb.to_dict())
    assert back.to_dict() == lb.to_dict()
    assert back.speech_ta == "தமிழ்நாட்டின் கல்வி உரிமை"
    assert back.talking_points[0]["ta"] == "முதல் புள்ளி"
    assert back.ideology["verdict"] == "aligned"


# ---------------- profiles ----------------

def test_profile_from_dict_drops_unknown_and_validates_policy_vocab():
    prof = LeaderProfile.from_dict({
        "leader_id": "x", "name": "X", "role": "MLA",
        "policy_areas": ["education", "not_a_real_area"],
        "bogus_key": 123,
    }, source="x.json").validate()
    assert not hasattr(prof, "bogus_key")
    assert prof.policy_areas == ["education"]  # off-list tag dropped


def test_seed_profiles_load_and_are_valid():
    profs = list_profiles()
    ids = {p.leader_id for p in profs}
    assert {"mk_stalin", "udhayanidhi_stalin", "kanimozhi", "duraimurugan"} <= ids
    stalin = get_profile("mk_stalin")
    assert stalin is not None and "Opposition" in stalin.role  # post-2026 reality
    # every seeded profile's policy_areas survived closed-vocab validation
    from backend.common.vocab import POLICY_AREAS
    for p in profs:
        assert all(a in POLICY_AREAS for a in p.policy_areas)


# ---------------- routing ----------------

def _education_brief() -> NarrativeBrief:
    return NarrativeBrief(
        id="evt_edu", primary_topic="education_policy",
        topics=["education_policy", "social_justice", "state_autonomy"],
        policy_areas=["education", "social_justice", "federalism", "centre_state_relations"],
        constituency_tags=[], salience="high", status="validated",
    )


def test_route_score_and_ranking():
    brief = _education_brief()
    stalin = get_profile("mk_stalin")
    dulux = get_profile("udhayanidhi_stalin")
    assert route_score(brief, stalin) >= 1
    assert route_score(brief, dulux) >= 1

    ranked = route_brief_to_leaders(brief, min_overlap=1)
    assert ranked, "education brief should route to at least one leader"
    leaders = [p.leader_id for p, _ in ranked]
    assert "mk_stalin" in leaders and "udhayanidhi_stalin" in leaders
    # scores are sorted descending
    scores = [s for _, s in ranked]
    assert scores == sorted(scores, reverse=True)


def test_route_threshold_excludes_nonmatching():
    brief = _education_brief()
    # an impossibly high threshold matches nobody
    assert route_brief_to_leaders(brief, min_overlap=99) == []


def test_route_constituency_match_counts():
    brief = NarrativeBrief(
        id="evt_c", primary_topic="law_and_order", topics=[], policy_areas=[],
        constituency_tags=["Katpadi"], status="validated",
    )
    dm = get_profile("duraimurugan")  # constituency == Katpadi
    assert route_score(brief, dm) >= 1


# ---------------- normalization / salvage ----------------

def test_normalize_talking_points_shapes_and_truncates():
    raw = [{"ta": "அ", "en": "a"}, "bare line", {"ta": "ஆ"}, {"en": "c"}, {}, {"ta": "extra", "en": "x"}]
    out = _normalize_talking_points(raw, n=5)
    assert len(out) == 5
    assert out[0] == {"ta": "அ", "en": "a"}
    assert out[1] == {"ta": "", "en": "bare line"}
    assert all(set(d) == {"ta", "en"} for d in out)


def test_normalize_str_list_filters_and_truncates():
    assert _normalize_str_list(["  a ", "", "b", "c"], n=2) == ["a", "b"]
    assert _normalize_str_list("not a list", n=2) == []


def test_salvage_json_object_recovers_truncated():
    assert _salvage_json_object('prefix {"a": 1} suffix') == {"a": 1}
    assert _salvage_json_object("no object here") is None


# ---------------- integration ----------------

@pytest.mark.integration
def test_generate_leader_brief_end_to_end():
    """Real GPT-4o + Layer 0 ideology_check. Requires OPENAI_API_KEY + corpus."""
    brief = NarrativeBrief(
        id="evt_edu", primary_topic="education_policy",
        topics=["education_policy", "social_justice"],
        policy_areas=["education", "social_justice"],
        significance="The TVK government has signalled it will drop DMK's NEET-exemption push.",
        recommended_frame={"ta": "கல்வி உரிமையைக் காப்போம்", "en": "We will defend the right to education"},
        opposition_risk="TVK will claim DMK politicised education.",
        salience="high", status="validated",
    )
    profile = get_profile("udhayanidhi_stalin")
    lb = generate_leader_brief(brief, profile)
    assert lb.id.startswith("lbr_")
    assert lb.speech_ta and lb.speech_en_gloss
    assert lb.talking_points and all(set(tp) == {"ta", "en"} for tp in lb.talking_points)
    assert lb.status in ("validated", "flagged")
    assert "verdict" in (lb.ideology or {})
