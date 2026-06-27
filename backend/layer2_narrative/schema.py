"""Layer 2 data model.

`Event` is a transient in-memory grouping of Layer 1 articles that describe one
political event (produced by cluster.py, consumed by narrative.py — never stored).

`NarrativeBrief` is the persisted output: a permanently-DMK-framed 3-part strategic
brief whose `recommended_frame` is re-validated through Layer 0 (the only outward-
facing claim in the brief). Field/serialization conventions mirror Layer 1's
schema.py so the SQLite + JSON-column patterns stay identical across layers.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from backend.layer1_ingestion.schema import IngestedArticle

# Brief lifecycle: validated (frame aligns with DMK doctrine) | flagged (the
# synthesized frame is misaligned / violates a core position -> human review).
BRIEF_STATUSES: list[str] = ["validated", "flagged"]


def make_event_id(primary_topic: str, article_ids: list[str]) -> str:
    """Deterministic id from the topic + the set of source articles, so the same
    cluster always yields the same id (idempotent re-runs). Order-independent."""
    key = f"{(primary_topic or '').strip().lower()}||" + "|".join(sorted(article_ids))
    return "evt_" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]


# JSON-serialized columns (list/dict) — store.py round-trips these through json.
_JSON_FIELDS = (
    "topics", "article_ids", "source_names", "opposition_beneficiary",
    "policy_areas", "constituency_tags", "recommended_frame", "ideology",
)


@dataclass
class Event:
    """Transient cluster of Layer 1 articles about one event. Not persisted."""
    primary_topic: str
    members: list["IngestedArticle"]
    article_ids: list[str]
    topics: list[str]
    salience: str                      # high | general (max over members)
    agg_relevance: float               # max dmk_relevance_score over members
    window_start: Optional[str]        # earliest member published_at (ISO)
    window_end: Optional[str]          # latest member published_at (ISO)
    opposition_beneficiary: list[str]  # union over members
    policy_areas: list[str]            # union over members
    constituency_tags: list[str]       # union over members

    @property
    def source_names(self) -> list[str]:
        seen, out = set(), []
        for m in self.members:
            if m.source_name not in seen:
                seen.add(m.source_name)
                out.append(m.source_name)
        return out


@dataclass
class NarrativeBrief:
    # --- identity / provenance ---
    id: str
    primary_topic: str
    topics: list[str] = field(default_factory=list)
    article_ids: list[str] = field(default_factory=list)
    source_names: list[str] = field(default_factory=list)
    n_articles: int = 0
    window_start: Optional[str] = None
    window_end: Optional[str] = None
    # --- aggregate signal carried from the event ---
    salience: str = "general"
    agg_relevance: float = 0.0
    opposition_beneficiary: list[str] = field(default_factory=list)
    policy_areas: list[str] = field(default_factory=list)
    constituency_tags: list[str] = field(default_factory=list)
    # --- the 3-part brief ---
    significance: str = ""                                  # English, ~2 paragraphs
    recommended_frame: dict = field(default_factory=dict)   # {"ta": str, "en": str}
    opposition_risk: str = ""                               # English; TVK/AIADMK/BJP
    # --- L2 -> L0 validation of recommended_frame.en ---
    ideology: dict = field(default_factory=dict)
    status: str = "validated"                              # validated | flagged
    # --- meta ---
    generation_model: Optional[str] = None
    ideology_version: Optional[str] = None
    created_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "primary_topic": self.primary_topic, "topics": self.topics,
            "article_ids": self.article_ids, "source_names": self.source_names,
            "n_articles": self.n_articles, "window_start": self.window_start,
            "window_end": self.window_end, "salience": self.salience,
            "agg_relevance": self.agg_relevance,
            "opposition_beneficiary": self.opposition_beneficiary,
            "policy_areas": self.policy_areas, "constituency_tags": self.constituency_tags,
            "significance": self.significance, "recommended_frame": self.recommended_frame,
            "opposition_risk": self.opposition_risk, "ideology": self.ideology,
            "status": self.status, "generation_model": self.generation_model,
            "ideology_version": self.ideology_version, "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "NarrativeBrief":
        known = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in d.items() if k in known})
