"""Topic normalization — collapse the model's free-form `topic` strings onto the
canonical ids in config/topics.yaml (via id / name / alias matching), so the same
issue from different documents always references one topic and stays queryable.

Per the deep-research-report "Canonical Ontology": every extracted position is
tagged with a canonical topic; aliases let synonyms collapse onto one id.
"""
from __future__ import annotations

import functools

from backend.common.config import topics as _topics_cfg


def _slug(s: str) -> str:
    """Lowercase, collapse separators to underscores: 'State Autonomy' -> 'state_autonomy'."""
    out = []
    for ch in (s or "").strip().lower():
        out.append(ch if ch.isalnum() else "_")
    return "_".join(filter(None, "".join(out).split("_")))


@functools.lru_cache(maxsize=1)
def _alias_map() -> dict[str, str]:
    """Build {slug -> canonical_id} from id, name, and aliases of every topic."""
    m: dict[str, str] = {}
    for t in _topics_cfg()["topics"]:
        cid = t["id"]
        for key in (cid, t.get("name", ""), *(t.get("aliases") or [])):
            slug = _slug(key)
            if slug:
                m.setdefault(slug, cid)
    return m


@functools.lru_cache(maxsize=1)
def canonical_ids() -> frozenset[str]:
    return frozenset(t["id"] for t in _topics_cfg()["topics"])


def normalize_topic(raw: str) -> tuple[str, bool]:
    """Map a raw topic to its canonical id.

    Returns (topic, matched):
      - matched=True  -> canonical id from the ontology
      - matched=False -> the cleaned slug of the input (kept, but flags an
                         ontology gap worth reviewing). Never silently discarded.
    """
    slug = _slug(raw)
    canon = _alias_map().get(slug)
    if canon:
        return canon, True
    return slug, False
