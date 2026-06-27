"""Step 2 verification: PositionStatement round-trips through ChromaDB metadata
without losing topic, policy_areas, or strength — and ids are deterministic."""
from backend.layer0_ideology.schema import PositionStatement, make_position_id


def _sample() -> PositionStatement:
    return PositionStatement(
        topic="language_policy",
        position="Oppose imposition of Hindi; safeguard Tamil in administration and judiciary",
        source_type="manifesto",
        source_title="DMK Manifesto 2024",
        strength="core",
        source_excerpt="rejects any move toward a single national language",
        source_language="en",
        source_authority=1.0,
        source_confidence=1.0,
        speaker=None,
        year=2024,
        policy_areas=["language_policy", "federalism"],
        constituency_relevance=["Chepauk"],
        ideology_version="DMK_v2026_1",
    )


def test_round_trip_preserves_key_fields():
    p = _sample()
    restored = PositionStatement.from_metadata_dict(p.to_metadata_dict())
    assert restored.topic == p.topic
    assert restored.policy_areas == p.policy_areas
    assert restored.strength == p.strength
    assert restored.constituency_relevance == p.constituency_relevance
    assert restored.id == p.id
    assert restored.speaker is None  # "" -> None restored
    assert restored.year == 2024


def test_deterministic_id():
    p1 = _sample()
    p2 = _sample()
    assert p1.id == p2.id
    assert p1.id == make_position_id(p1.source_title, p1.topic, p1.position)


def test_embedding_text_combines_topic_and_position():
    p = _sample()
    txt = p.to_embedding_text()
    assert txt.startswith("language_policy:")
    assert "Hindi" in txt
