"""The atomic unit of Layer 0: ``PositionStatement``.

THE MOST IMPORTANT FILE IN LAYER 0. Get a field wrong and you re-extract and
re-embed the whole corpus. Read every field before trusting it.

Carries the deep-research-report's (Evidence, Position, Interpretation) idea:
  - Evidence       -> source_excerpt (+ source_* provenance fields)
  - Position       -> position (paraphrased English stance)
  - Interpretation -> produced later by the alignment judge (ideology_check)
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Optional

# Shared closed vocabularies live in common (Layer 1 enrichment reuses them).
from backend.common.vocab import POLICY_AREAS, SOURCE_TYPES, STRENGTHS  # noqa: F401


def make_position_id(source_title: str, topic: str, position: str) -> str:
    """Deterministic id: same (source, topic, position) always yields the same id,
    so re-running extraction on an unchanged document UPSERTS instead of duplicating.
    """
    raw = f"{source_title.strip()}||{topic.strip()}||{position.strip()}".lower()
    return "pos_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


@dataclass
class PositionStatement:
    # --- identity ---
    topic: str                      # canonical topic id (see config/topics.yaml)
    position: str                   # the stance, paraphrased in English (never a long quote)
    source_type: str                # one of SOURCE_TYPES
    source_title: str
    strength: str = "stated"        # one of STRENGTHS

    # --- evidence / provenance ---
    source_excerpt: str = ""        # short, PARAPHRASED — copyrighted; never long verbatim
    source_page_or_section: Optional[str] = None
    source_language: str = "en"     # ta / en / mixed
    source_doc_id: Optional[str] = None
    provenance: Optional[str] = None
    source_confidence: float = 0.5
    source_authority: float = 0.5

    # --- attribution ---
    speaker: Optional[str] = None   # null = institutional/party position
    year: Optional[int] = None
    date: Optional[str] = None

    # --- original language nuance ---
    position_original_language: Optional[str] = None

    # --- versioning / lifecycle ---
    ideology_version: Optional[str] = None
    superseded_by: Optional[str] = None
    active: bool = True

    # --- tags ---
    policy_areas: list[str] = field(default_factory=list)
    constituency_relevance: list[str] = field(default_factory=list)

    # --- identity (computed) ---
    id: str = ""

    def __post_init__(self) -> None:
        if not self.id:
            self.id = make_position_id(self.source_title, self.topic, self.position)

    def to_embedding_text(self) -> str:
        """topic + position — more surface area for the embedder than position alone."""
        return f"{self.topic}: {self.position}"

    # Chroma metadata is FLAT (str/int/float/bool) — list fields get JSON-stringified.
    _LIST_FIELDS = ("policy_areas", "constituency_relevance")

    def to_metadata_dict(self) -> dict:
        d = asdict(self)
        for lf in self._LIST_FIELDS:
            d[lf] = json.dumps(d.get(lf) or [], ensure_ascii=False)
        return {k: ("" if v is None else v) for k, v in d.items()}

    @classmethod
    def from_metadata_dict(cls, d: dict) -> "PositionStatement":
        d = dict(d)
        for lf in cls._LIST_FIELDS:
            val = d.get(lf)
            if isinstance(val, str):
                d[lf] = json.loads(val) if val else []
            elif val is None:
                d[lf] = []
        nullable = (
            "source_page_or_section", "source_doc_id", "provenance", "speaker",
            "date", "position_original_language", "ideology_version", "superseded_by",
        )
        for nf in nullable:
            if d.get(nf) == "":
                d[nf] = None
        if d.get("year") == "":
            d["year"] = None
        known = set(cls.__dataclass_fields__.keys())
        return cls(**{k: v for k, v in d.items() if k in known})
