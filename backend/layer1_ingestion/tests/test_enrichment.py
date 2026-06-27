"""Acceptance test for the DMK-aware enrichment step (mirrors Layer 0's
acceptance test, applied to enrichment instead of validation).

The CASES below split into clearly DMK-relevant items (should score HIGH and,
when a topic resolves, populate ideology context via the L1->L0 call) and clearly
irrelevant items (should score LOW and skip the ideology_check call).

The live test is marked `integration` (real Gemini + Layer 0 corpus). Run with:
  pytest backend/layer1_ingestion/tests/test_enrichment.py -m integration
The default `pytest` run skips it (pytest.ini: addopts = -m "not integration").
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from backend.layer1_ingestion.enrich import enrich_item
from backend.layer1_ingestion.schema import (
    IngestedArticle, content_hash, make_article_id,
)

# (text, expected_relevant)  — half relevant, half not.
CASES: list[tuple[str, bool]] = [
    ("CM M.K. Stalin announced a new welfare scheme for women in Tamil Nadu, "
     "expanding the Kalaignar Magalir Urimai Thogai monthly assistance.", True),
    ("DMK reiterated its opposition to NEET and demanded exemption for Tamil Nadu "
     "students, calling the exam socially unjust.", True),
    ("The Union government's three-language formula in the new education policy "
     "drew sharp criticism from DMK as Hindi imposition on Tamil Nadu.", True),
    ("Tamil Nadu government moved the Supreme Court over the Cauvery water release "
     "dispute, asserting the state's riparian rights against Karnataka.", True),
    ("AIADMK and BJP attacked the DMK government over law-and-order, citing recent "
     "incidents in Chennai, seeking to corner the ruling party.", True),
    ("Udhayanidhi Stalin launched a youth employment and sports infrastructure "
     "initiative in his Chepauk-Thiruvallikeni constituency.", True),
    ("The Governor's delay in granting assent to bills passed by the Tamil Nadu "
     "Assembly reignited the state-autonomy and federalism debate.", True),
    ("TVK chief Vijay addressed a rally criticising the DMK government's handling "
     "of unemployment, positioning his party for the next election.", True),
    ("India won the cricket test match against Australia by five wickets in "
     "Melbourne as the bowlers dominated the final session.", False),
    ("A new smartphone with a faster processor and improved camera was launched "
     "today at a global technology event.", False),
    ("Heavy rainfall is expected across coastal regions this weekend, the "
     "meteorological department said in its routine bulletin.", False),
    ("Scientists discovered a new species of deep-sea fish off the Pacific coast, "
     "according to a marine biology journal.", False),
    ("The stock market closed higher today as global technology shares rallied on "
     "optimism about earnings.", False),
    ("A popular Tamil film completed fifty days in theatres, with the producers "
     "hosting a celebration for the cast and crew.", False),
    ("A local bakery in Coimbatore introduced a new line of millet-based desserts "
     "that became popular with health-conscious customers.", False),
    ("An international football club signed a new striker ahead of the upcoming "
     "league season, the club confirmed.", False),
]


def _article(text: str, lang: str = "en") -> IngestedArticle:
    url = f"https://test.local/{content_hash('t', text)[:12]}"
    now = datetime.now(timezone.utc).isoformat()
    return IngestedArticle(
        id=make_article_id(url), source_id="manual_field", source_name="Test",
        source_type="media", title=text[:60], raw_text=text, raw_language=lang,
        content_hash=content_hash(text[:60], text), fetched_at=now, url=url,
        translated_text=text,  # already English so enrich uses it directly
    )


@pytest.mark.integration
@pytest.mark.parametrize("text,expected_relevant", CASES)
def test_relevance_separation(text, expected_relevant):
    art = enrich_item(_article(text))
    # closed-vocab invariants always hold
    assert art.dmk_stance in ("opportunity", "neutral", "risk")
    assert art.salience in ("high", "general")
    assert 0.0 <= art.dmk_relevance_score <= 1.0
    if expected_relevant:
        assert art.dmk_relevance_score >= 0.5, f"expected relevant: {text[:50]}"
        assert art.status in ("ready",)
        # When a topic resolved, the L1->L0 ideology_check must have populated context.
        if art.topic_tags:
            assert art.ideology.get("verdict") in (
                "aligned", "partially_aligned", "misaligned")
    else:
        assert art.dmk_relevance_score < 0.5, f"expected irrelevant: {text[:50]}"
        assert art.status == "filtered"
        assert art.ideology == {}


@pytest.mark.integration
def test_l1_to_l0_wiring_end_to_end():
    """The headline integration: a DMK-relevant item carries a real Layer 0 verdict."""
    art = enrich_item(_article(
        "DMK demands NEET exemption for Tamil Nadu, calling it a matter of social "
        "justice and state autonomy in education."))
    assert art.status == "ready"
    assert art.dmk_relevance_score >= 0.5
    assert art.topic_tags, "expected at least one canonical topic to resolve"
    assert art.ideology.get("verdict") in ("aligned", "partially_aligned", "misaligned")
    assert "latency_seconds" in art.ideology
