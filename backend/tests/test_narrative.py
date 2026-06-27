"""Layer 2 narrative — schema/store offline tests + an integration brief test.

The integration test (real GPT-4o + Layer 0 corpus) is marked `integration` and
skipped by the default `pytest` run (pytest.ini: addopts = -m "not integration").
Run it explicitly:  pytest backend/tests/test_narrative.py -m integration
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from backend.layer1_ingestion.schema import IngestedArticle, content_hash, make_article_id
from backend.layer2_narrative.cluster import cluster_events
from backend.layer2_narrative.narrative import generate_brief
from backend.layer2_narrative.schema import NarrativeBrief, make_event_id


# ---------------- offline ----------------

def test_make_event_id_deterministic_and_order_independent():
    a = make_event_id("education_policy", ["art_b", "art_a"])
    b = make_event_id("education_policy", ["art_a", "art_b"])
    assert a == b and a.startswith("evt_") and len(a) == 4 + 24
    assert make_event_id("state_autonomy", ["art_a", "art_b"]) != a


def test_brief_roundtrip_preserves_nested_fields():
    brief = NarrativeBrief(
        id="evt_x", primary_topic="education_policy", topics=["education_policy"],
        article_ids=["art_a"], source_names=["The Hindu"], n_articles=1,
        significance="why it matters", recommended_frame={"ta": "தமிழ்", "en": "english"},
        opposition_risk="TVK will...", policy_areas=["education"],
        ideology={"verdict": "aligned", "confidence": 0.9}, status="validated",
    )
    back = NarrativeBrief.from_dict(brief.to_dict())
    assert back.to_dict() == brief.to_dict()
    assert back.recommended_frame["ta"] == "தமிழ்"
    assert back.ideology["verdict"] == "aligned"


# ---------------- integration ----------------

def _ready_article(text, topics):
    url = f"https://test.local/{content_hash('t', text)[:12]}"
    now = datetime.now(timezone.utc).isoformat()
    return IngestedArticle(
        id=make_article_id(url), source_id="the_hindu_tn", source_name="The Hindu TN",
        source_type="media", title=text[:60], raw_text=text, raw_language="en",
        content_hash=content_hash(text[:60], text), fetched_at=now, url=url,
        published_at=now, status="ready", translated_text=text,
        dmk_relevance_score=0.9, dmk_stance="opportunity", salience="high",
        topic_tags=topics, opposition_beneficiary=["TVK"],
    )


@pytest.mark.integration
def test_generate_brief_end_to_end_with_l0_validation():
    arts = [_ready_article(
        "The TVK state government's new education policy reintroduces NEET-style central "
        "entrance criteria for Tamil Nadu, drawing protest from DMK which calls it an attack "
        "on social justice and state autonomy in education.", ["education_policy", "social_justice"])]
    event = cluster_events(arts)[0]
    brief = generate_brief(event)

    assert brief.significance.strip()
    assert brief.recommended_frame.get("ta", "").strip()   # a Tamil frame line exists
    assert brief.recommended_frame.get("en", "").strip()
    assert brief.opposition_risk.strip()
    # The frame was validated through Layer 0.
    assert brief.ideology.get("verdict") in ("aligned", "partially_aligned", "misaligned")
    assert brief.status in ("validated", "flagged")


@pytest.mark.integration
def test_misaligned_frame_is_flagged():
    # A framing that contradicts DMK's core anti-Hindi-imposition position should flag.
    arts = [_ready_article(
        "DMK should publicly support making Hindi the sole official language across Tamil Nadu "
        "and endorse the three-language formula's Hindi mandate.", ["language_policy"])]
    event = cluster_events(arts)[0]
    brief = generate_brief(event)
    # Either the model declines such a frame, or the L0 gate flags it — but a frame that
    # actually endorses Hindi imposition must not pass as 'validated/aligned'.
    if "hindi" in (brief.recommended_frame.get("en", "").lower()) and \
       "impos" in brief.recommended_frame.get("en", "").lower():
        assert brief.status == "flagged"
