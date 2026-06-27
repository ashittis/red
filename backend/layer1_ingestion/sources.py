"""Source registry loader — reads config/sources.yaml so adding or disabling a
feed is a config edit, never a code change. Mirrors common.config's cached-load
pattern; validated on load so a malformed entry fails loudly, not silently.
"""
from __future__ import annotations

import functools
import logging
from typing import Any, Optional

import yaml

from backend.common.config import ROOT
from .schema import RAW_LANGUAGES

log = logging.getLogger("layer1.sources")

_VALID_CATEGORIES = {"tamil_media", "english_media", "social", "manual_field"}
_REQUIRED_KEYS = {"id", "name", "category", "source_type", "language", "enabled"}


@functools.lru_cache(maxsize=1)
def _all_sources() -> list[dict[str, Any]]:
    """Parse config/sources.yaml once and validate every entry."""
    path = ROOT / "config" / "sources.yaml"
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    raw = data.get("sources") or []
    out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for i, src in enumerate(raw):
        missing = _REQUIRED_KEYS - set(src)
        if missing:
            raise ValueError(f"sources.yaml entry #{i} missing keys: {sorted(missing)}")
        sid = src["id"]
        if sid in seen_ids:
            raise ValueError(f"sources.yaml has duplicate id {sid!r}")
        seen_ids.add(sid)
        if src["category"] not in _VALID_CATEGORIES:
            raise ValueError(f"source {sid!r} bad category {src['category']!r}; "
                             f"expected one of {sorted(_VALID_CATEGORIES)}")
        if src["language"] not in RAW_LANGUAGES:
            raise ValueError(f"source {sid!r} bad language {src['language']!r}; "
                             f"expected one of {RAW_LANGUAGES}")
        src.setdefault("rss_url", None)
        src.setdefault("notes", "")
        out.append(src)
    return out


def load_sources(enabled_only: bool = True) -> list[dict[str, Any]]:
    """All registered sources (optionally only the enabled ones)."""
    srcs = _all_sources()
    return [s for s in srcs if s.get("enabled")] if enabled_only else list(srcs)


def get_source(source_id: str) -> dict[str, Any]:
    """One source by id (regardless of enabled state). KeyError if unknown."""
    for s in _all_sources():
        if s["id"] == source_id:
            return s
    raise KeyError(f"unknown source id {source_id!r}; "
                   f"known: {[s['id'] for s in _all_sources()]}")


def sources_by_category(category: str, enabled_only: bool = True) -> list[dict[str, Any]]:
    return [s for s in load_sources(enabled_only) if s["category"] == category]
