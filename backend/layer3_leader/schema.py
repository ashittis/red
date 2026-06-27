"""Layer 3 data model.

Two units:

`LeaderProfile` is REFERENCE data hand-authored as `profiles/<leader_id>.json` —
who a leader is, how they talk, what they own, and which closed-vocab policy areas
they map to (the field that drives brief->leader routing). It is loaded and
validated by profiles.py; it is never written to SQLite.

`LeaderBrief` is the PERSISTED output: for one (Narrative brief x leader) pairing,
the per-leader bundle — positioning, a Tamil speech draft (+ English gloss for
review), bilingual talking points, and a "what not to say" list — whose speech is
re-validated through Layer 0's ideology_check (the outward-facing public utterance).

Field/serialization conventions mirror Layer 1/2 schema.py so the SQLite + JSON-
column patterns stay identical across layers.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from typing import Any, Optional

from backend.common.vocab import POLICY_AREAS
from backend.layer1_ingestion.schema import _coerce_to_vocab

log = logging.getLogger("layer3.schema")

# Leader-brief lifecycle: validated (speech aligns with DMK doctrine) | flagged
# (the synthesized speech is misaligned / violates a core position -> human review).
LEADER_BRIEF_STATUSES: list[str] = ["validated", "flagged"]


def make_leader_brief_id(brief_id: str, leader_id: str) -> str:
    """Deterministic id from the source brief + leader, so the same pairing always
    yields the same id (idempotent re-runs). Mirrors make_event_id."""
    key = f"{(brief_id or '').strip()}||{(leader_id or '').strip().lower()}"
    return "lbr_" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]


# JSON-serialized columns (list/dict) on LeaderBrief — store.py round-trips these.
_JSON_FIELDS = (
    "topics", "policy_areas", "constituency_tags", "opposition_beneficiary",
    "talking_points", "what_not_to_say", "ideology",
)


@dataclass
class LeaderProfile:
    """One DMK leader's reference profile. Loaded from JSON, validated, not stored.

    `policy_areas`, `topics`, and `constituency_issues` are the closed-vocab/tag
    fields routing matches against a NarrativeBrief — keep them populated.
    """
    leader_id: str                       # slug, matches the filename stem
    name: str
    role: str                            # post-2026: e.g. "Leader of the Opposition"
    constituency: Optional[str] = None
    assembly_segment: Optional[str] = None
    photo_url: Optional[str] = None      # resolved from Wikipedia/ECI by resolve_leader_photos.py; null -> initials avatar
    communication_style: dict = field(default_factory=dict)   # {tone, language_mix, signature_phrases[], avoids[]}
    focus_areas: list[str] = field(default_factory=list)      # free-text priorities (as opposition)
    constituency_issues: list[str] = field(default_factory=list)
    policy_areas: list[str] = field(default_factory=list)     # subset of vocab.POLICY_AREAS (routing)
    topics: list[str] = field(default_factory=list)           # canonical topic ids this leader owns (routing)
    approval_indicators: dict = field(default_factory=dict)
    recent_speeches: list[str] = field(default_factory=list)  # optional; future Layer 1/4 fed

    # The keys we knowingly accept from a profile JSON; anything else is warned on.
    _KNOWN_KEYS = frozenset({
        "leader_id", "name", "role", "constituency", "assembly_segment",
        "photo_url", "communication_style", "focus_areas", "constituency_issues",
        "policy_areas", "topics", "approval_indicators", "recent_speeches",
    })

    def validate(self, source: str = "") -> "LeaderProfile":
        """Coerce policy_areas to the closed vocab (drop+warn off-list). Idempotent;
        returns self so callers can chain. Logs nothing fatal — a profile never
        crashes a run."""
        self.policy_areas = _coerce_to_vocab(
            self.policy_areas, POLICY_AREAS, "policy_area", source or self.leader_id
        )
        return self

    @classmethod
    def from_dict(cls, d: dict[str, Any], source: str = "") -> "LeaderProfile":
        unknown = set(d) - cls._KNOWN_KEYS
        for k in sorted(unknown):
            log.warning("profile %s: ignoring unknown key %r", source or d.get("leader_id"), k)
        known = {k: v for k, v in d.items() if k in cls._KNOWN_KEYS}
        return cls(**known)

    def to_dict(self) -> dict[str, Any]:
        return {
            "leader_id": self.leader_id, "name": self.name, "role": self.role,
            "constituency": self.constituency, "assembly_segment": self.assembly_segment,
            "photo_url": self.photo_url,
            "communication_style": self.communication_style, "focus_areas": self.focus_areas,
            "constituency_issues": self.constituency_issues, "policy_areas": self.policy_areas,
            "topics": self.topics, "approval_indicators": self.approval_indicators,
            "recent_speeches": self.recent_speeches,
        }

    @property
    def avoids(self) -> list[str]:
        v = (self.communication_style or {}).get("avoids")
        return v if isinstance(v, list) else []


@dataclass
class LeaderBrief:
    # --- identity / provenance ---
    id: str                              # deterministic from (brief_id, leader_id)
    brief_id: str                        # source NarrativeBrief id (evt_…)
    leader_id: str
    leader_name: str
    primary_topic: str
    topics: list[str] = field(default_factory=list)
    # --- aggregate signal carried from the brief ---
    salience: str = "general"
    policy_areas: list[str] = field(default_factory=list)
    constituency_tags: list[str] = field(default_factory=list)
    opposition_beneficiary: list[str] = field(default_factory=list)
    # --- the per-leader output bundle ---
    positioning: str = ""                                    # English strategic recommendation
    speech_ta: str = ""                                      # Tamil draft (~target_words)
    speech_en_gloss: str = ""                                # English gloss of the speech (review aid)
    talking_points: list[dict] = field(default_factory=list) # [{"ta": str, "en": str}, …]
    what_not_to_say: list[str] = field(default_factory=list) # short English cautions
    # --- L3 -> L0 validation of the speech (the outward-facing utterance) ---
    ideology: dict = field(default_factory=dict)
    status: str = "validated"                                # validated | flagged
    # --- meta ---
    generation_model: Optional[str] = None
    ideology_version: Optional[str] = None
    source_brief_status: Optional[str] = None                # the L2 brief's status at gen time
    created_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "brief_id": self.brief_id, "leader_id": self.leader_id,
            "leader_name": self.leader_name, "primary_topic": self.primary_topic,
            "topics": self.topics, "salience": self.salience,
            "policy_areas": self.policy_areas, "constituency_tags": self.constituency_tags,
            "opposition_beneficiary": self.opposition_beneficiary,
            "positioning": self.positioning, "speech_ta": self.speech_ta,
            "speech_en_gloss": self.speech_en_gloss, "talking_points": self.talking_points,
            "what_not_to_say": self.what_not_to_say, "ideology": self.ideology,
            "status": self.status, "generation_model": self.generation_model,
            "ideology_version": self.ideology_version,
            "source_brief_status": self.source_brief_status, "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "LeaderBrief":
        known = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in d.items() if k in known})
