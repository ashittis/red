"""Layer 4 data model — three units flowing through the social-intelligence pipeline.

  SocialPost          the atomic raw unit (one X post / YouTube comment / Reddit item)
  SentimentSnapshot   an aggregate over (topic, time-window) — NOT per-post
  EmergingNarrative   the spike-detection output

Cross-layer contract (same discipline as Layers 0-1): `related_topic_tags` MUST be
canonical ids from config/topics.yaml (via Layer 0's `normalize_topic`), and the
strategic `dmk_stance` on a snapshot reuses Layer 1's EXACT closed vocab
(`opportunity | neutral | risk`) — we do NOT invent a second incompatible scale.
Raw voter sentiment and strategic stance are genuinely different axes, so a snapshot
carries BOTH: `sentiment_distribution` (observed pos/neg/neutral/mixed counts) and
`dmk_stance` (the cross-layer-compatible strategic read).

The aggregate units (SentimentSnapshot.sentiment_distribution etc.) are only POPULATED
by the deferred two-pass sentiment / spike stages; their columns are defined now so the
store schema is stable and the seam is explicit.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from typing import Any, Optional

# Reuse, don't redefine: the strategic stance vocab and the generic coercion helpers
# already live in Layer 1; the topic ontology in Layer 0.
from backend.layer1_ingestion.schema import (  # noqa: F401  (re-exported for tests)
    DMK_STANCES,
    _coerce_one,
    _coerce_to_vocab,
)

log = logging.getLogger("layer4.schema")

# Which platform a post came from — also the SocialPost.source_type value.
SOCIAL_PLATFORMS: list[str] = ["youtube", "x", "reddit"]
RAW_LANGUAGES: list[str] = ["ta", "en", "mixed"]
# Observed voter-sentiment buckets (the distribution axis, distinct from dmk_stance).
SENTIMENT_LABELS: list[str] = ["positive", "negative", "neutral", "mixed"]


def _hash_id(prefix: str, *parts: str) -> str:
    """Deterministic id from key parts (mirrors Layer 1's make_article_id):
    same input -> same id, so re-fetch/re-aggregate never duplicates a row."""
    raw = "||".join((p or "").strip() for p in parts).lower()
    return f"{prefix}_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def make_post_id(source_type: str, source_id: str) -> str:
    """Id from the platform + the platform's own post/comment id (the dedup key)."""
    return _hash_id("sop", source_type, source_id)


def make_snapshot_id(topic: str, window_start: str, window_end: str) -> str:
    """One snapshot per (topic, window)."""
    return _hash_id("sns", topic, window_start, window_end)


def make_narrative_id(topic: str, detected_at: str) -> str:
    return _hash_id("enm", topic, detected_at)


# --------------------------------------------------------------------------- #
# SocialPost — atomic raw unit
# --------------------------------------------------------------------------- #

_POST_JSON_FIELDS = ("related_topic_tags",)


@dataclass
class SocialPost:
    # --- provenance ---
    id: str
    source_type: str            # youtube | x | reddit  (the platform)
    source_id: str              # the platform's OWN post/comment id — dedup on re-fetch
    source_name: str            # registry entry name, e.g. "Kalaignar TV (YouTube)"
    raw_text: str
    raw_language: str           # ta | en | mixed
    fetched_at: str             # ISO8601
    posted_at: Optional[str] = None
    # Loosely identifying only — sentiment signal, not individual surveillance.
    author_handle: Optional[str] = None
    engagement_count: int = 0   # likes / views / upvotes — whatever the platform exposes
    related_topic_tags: list[str] = field(default_factory=list)  # canonical topics.yaml ids
    related_leader: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "source_type": self.source_type, "source_id": self.source_id,
            "source_name": self.source_name, "raw_text": self.raw_text,
            "raw_language": self.raw_language, "fetched_at": self.fetched_at,
            "posted_at": self.posted_at, "author_handle": self.author_handle,
            "engagement_count": self.engagement_count,
            "related_topic_tags": self.related_topic_tags, "related_leader": self.related_leader,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SocialPost":
        known = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in d.items() if k in known})


# --------------------------------------------------------------------------- #
# SentimentSnapshot — aggregate over (topic, window). Computed fields populated
# only by the deferred two-pass sentiment stage.
# --------------------------------------------------------------------------- #

_SNAPSHOT_JSON_FIELDS = ("sentiment_distribution", "dominant_themes", "sample_post_ids")


@dataclass
class SentimentSnapshot:
    id: str
    topic: str
    window_start: str           # ISO8601
    window_end: str
    n_posts: int = 0
    # Observed voter-sentiment axis: counts per SENTIMENT_LABELS bucket.
    sentiment_distribution: dict = field(default_factory=dict)
    # Strategic axis — reuses Layer 1's EXACT closed vocab (opportunity|neutral|risk).
    dmk_stance: str = "neutral"
    dominant_themes: list[str] = field(default_factory=list)   # paraphrased, not verbatim
    sample_post_ids: list[str] = field(default_factory=list)    # a handful, for spot-checks
    # --- meta (set when the deferred sentiment stage runs) ---
    classification_model: Optional[str] = None
    generated_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "topic": self.topic, "window_start": self.window_start,
            "window_end": self.window_end, "n_posts": self.n_posts,
            "sentiment_distribution": self.sentiment_distribution, "dmk_stance": self.dmk_stance,
            "dominant_themes": self.dominant_themes, "sample_post_ids": self.sample_post_ids,
            "classification_model": self.classification_model, "generated_at": self.generated_at,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SentimentSnapshot":
        known = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in d.items() if k in known})


# --------------------------------------------------------------------------- #
# EmergingNarrative — spike-detection output (deferred stage)
# --------------------------------------------------------------------------- #

_NARRATIVE_JSON_FIELDS: tuple[str, ...] = ()


@dataclass
class EmergingNarrative:
    id: str
    topic: str
    detected_at: str            # ISO8601
    description: str = ""       # paraphrased summary of what's spiking and why
    volume_multiplier: float = 0.0   # how far above baseline
    baseline_volume: float = 0.0     # trailing-window avg (transparency for tuning)
    current_volume: float = 0.0
    # null = this is spiking and NO Layer 2 brief covers it yet (the actionable signal).
    related_brief_id: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "topic": self.topic, "detected_at": self.detected_at,
            "description": self.description, "volume_multiplier": self.volume_multiplier,
            "baseline_volume": self.baseline_volume, "current_volume": self.current_volume,
            "related_brief_id": self.related_brief_id,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "EmergingNarrative":
        known = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in d.items() if k in known})
