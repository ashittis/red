"""Closed, shared vocabularies. Kept in `common` because they're cross-layer:
Layer 0 position tags and Layer 1 enrichment tags MUST draw from the same
POLICY_AREAS list, or they drift apart and stop matching at query time.
"""
from __future__ import annotations

# Coarse policy tags shared between Layer 0 positions and Layer 1 enrichment.
POLICY_AREAS: list[str] = [
    "federalism",
    "language_policy",
    "social_justice",
    "social_welfare",
    "caste",
    "religion",
    "economic_policy",
    "womens_rights",
    "education",
    "healthcare",
    "agriculture",
    "industry_labour",
    "environment",
    "law_order",
    "centre_state_relations",
]

# Where a position came from (PHASE0 types + curated-source categories).
SOURCE_TYPES: list[str] = [
    "manifesto",
    "speech",
    "resolution",
    "policy_doc",
    "press_release",
    "assembly_record",
    "foundational_ideology",
    "leadership_archive",
    "party_publication",
    "literature",
    "archive",
    "academic_reference",
]

# How binding a position is — drives validation severity downstream.
STRENGTHS: list[str] = ["core", "stated", "implied"]

SOURCE_LANGUAGES: list[str] = ["ta", "en", "mixed"]
