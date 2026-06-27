"""Layer 1 data model — the atomic unit flowing through the ingestion pipeline.

One `IngestedArticle` carries a news/intel item from raw fetch all the way to a
DMK-enriched, ideology-tagged record. The `status` field tracks where in the
pipeline it currently sits, so a stuck/partial item is debuggable.

Cross-layer contract: `policy_areas` MUST draw from `common.vocab.POLICY_AREAS`
and `topic_tags` MUST be canonical ids from `config/topics.yaml` (via Layer 0's
`normalize_topic`), so Layer 1 tags stay queryable against Layer 0 positions.
The small Layer-1-only enums below (stance/salience/opposition) are closed too —
the model never invents values; `_coerce_to_vocab` drops anything off-list.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import urlsplit, urlunsplit

log = logging.getLogger("layer1.schema")

# --- Layer-1-only closed vocabularies (enrichment outputs) ---
DMK_STANCES: list[str] = ["opportunity", "neutral", "risk"]
SALIENCE_LEVELS: list[str] = ["high", "general"]
# 2026 TN politics: TVK (Vijay) is a live opposition entity alongside AIADMK/BJP.
OPPOSITION_ENTITIES: list[str] = ["AIADMK", "BJP", "TVK", "others", "none"]
# Pipeline lifecycle. "filtered" = enriched but below the relevance threshold
# (kept in the store for audit, not handed to Layer 2).
STATUSES: list[str] = ["raw", "deduped", "translated", "enriched", "ready", "filtered"]

RAW_LANGUAGES: list[str] = ["ta", "en", "mixed"]


def canonical_url(url: str) -> str:
    """Normalize a URL for stable de-duplication: drop fragment + query, lowercase
    scheme/host, strip a trailing slash. Non-http identifiers (e.g. "manual://...")
    pass through largely untouched."""
    try:
        parts = urlsplit(url.strip())
    except (ValueError, AttributeError):
        return (url or "").strip()
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    path = parts.path.rstrip("/") or parts.path
    return urlunsplit((scheme, netloc, path, "", ""))


def make_article_id(url: str) -> str:
    """Deterministic id from the canonical URL (mirrors Layer 0's make_position_id):
    same article -> same id, so re-fetching never duplicates a row."""
    raw = canonical_url(url).lower()
    return "art_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def content_hash(title: str, raw_text: str) -> str:
    """Change-detection hash over the article's content (title + body)."""
    blob = f"{(title or '').strip()}\n\n{(raw_text or '').strip()}"
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _coerce_to_vocab(raw: Any, allowed: list[str], label: str, source: str = "") -> list[str]:
    """Keep only values inside the closed `allowed` list; drop+warn the rest.
    Never crashes on a malformed model output. Mirrors Layer 0's _coerce_policy_areas."""
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for tag in raw:
        if tag in allowed and tag not in out:
            out.append(tag)
        elif tag not in allowed:
            log.warning("dropping invented %s %r%s", label, tag, f" from {source}" if source else "")
    return out


def _coerce_one(raw: Any, allowed: list[str], default: str) -> str:
    """Coerce a single closed-vocab value; fall back to `default` if off-list."""
    return raw if isinstance(raw, str) and raw in allowed else default


# JSON-serialized columns (list/dict) — store.py round-trips these through json.
_JSON_FIELDS = (
    "opposition_beneficiary", "constituency_tags", "policy_areas",
    "topic_tags", "topics_unmatched", "ideology",
)


@dataclass
class IngestedArticle:
    # --- provenance ---
    id: str
    source_id: str
    source_name: str
    source_type: str            # free Layer 1 provenance tag (e.g. "media"); not vocab.SOURCE_TYPES
    title: str
    raw_text: str
    raw_language: str           # ta | en | mixed
    content_hash: str
    fetched_at: str             # ISO8601
    url: Optional[str] = None   # nullable (manual field intel may have none)
    published_at: Optional[str] = None

    # --- pipeline lifecycle ---
    status: str = "raw"         # raw | deduped | translated | enriched | ready | filtered
    dedup_cluster_id: Optional[str] = None   # -> canonical item id if a near-dup; canonical = None
    translated_text: Optional[str] = None    # English; what downstream layers read by default

    # --- DMK enrichment (closed-vocab) ---
    dmk_relevance_score: float = 0.0
    dmk_stance: str = "neutral"              # opportunity | neutral | risk
    salience: str = "general"                # high | general
    opposition_beneficiary: list[str] = field(default_factory=list)
    constituency_tags: list[str] = field(default_factory=list)
    policy_areas: list[str] = field(default_factory=list)      # subset of vocab.POLICY_AREAS
    topic_tags: list[str] = field(default_factory=list)        # canonical topics.yaml ids
    topics_unmatched: list[str] = field(default_factory=list)  # slugs that didn't resolve (gap flag)
    relevant_leader: Optional[str] = None
    dmk_framing: Optional[str] = None        # one-sentence proposed DMK public framing

    # --- ideology (Layer 0 result, nested) — populated only when relevance gate passes ---
    ideology: dict = field(default_factory=dict)

    # --- meta ---
    enrichment_model: Optional[str] = None
    translation_model: Optional[str] = None
    ideology_version: Optional[str] = None
    enriched_at: Optional[str] = None

    # ---- serialization ----
    def to_dict(self) -> dict[str, Any]:
        """Native-Python dict (lists/dicts intact) for JSON output + inspection."""
        return {
            "id": self.id, "source_id": self.source_id, "source_name": self.source_name,
            "source_type": self.source_type, "title": self.title, "raw_text": self.raw_text,
            "raw_language": self.raw_language, "content_hash": self.content_hash,
            "fetched_at": self.fetched_at, "url": self.url, "published_at": self.published_at,
            "status": self.status, "dedup_cluster_id": self.dedup_cluster_id,
            "translated_text": self.translated_text,
            "dmk_relevance_score": self.dmk_relevance_score, "dmk_stance": self.dmk_stance,
            "salience": self.salience, "opposition_beneficiary": self.opposition_beneficiary,
            "constituency_tags": self.constituency_tags, "policy_areas": self.policy_areas,
            "topic_tags": self.topic_tags, "topics_unmatched": self.topics_unmatched,
            "relevant_leader": self.relevant_leader, "dmk_framing": self.dmk_framing,
            "ideology": self.ideology, "enrichment_model": self.enrichment_model,
            "translation_model": self.translation_model, "ideology_version": self.ideology_version,
            "enriched_at": self.enriched_at,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "IngestedArticle":
        """Inverse of to_dict — tolerant of missing keys (defaults apply)."""
        known = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in d.items() if k in known})
