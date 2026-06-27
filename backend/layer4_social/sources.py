"""Layer 4 social-source registry loader.

Reads the `social_sources:` block of config/sources.yaml (a SEPARATE top-level key
from Layer 1's `sources:`, so the two registries never collide). Same cached-load +
validate-on-load discipline as layer1/sources.py — a malformed entry fails loudly.
"""
from __future__ import annotations

import functools
import logging
from typing import Any

import yaml

from backend.common.config import ROOT
from .schema import RAW_LANGUAGES, SOCIAL_PLATFORMS

log = logging.getLogger("layer4.sources")

_REQUIRED_KEYS = {"id", "name", "platform", "language", "enabled"}


@functools.lru_cache(maxsize=1)
def _all_sources() -> list[dict[str, Any]]:
    """Parse config/sources.yaml's `social_sources:` once and validate each entry."""
    path = ROOT / "config" / "sources.yaml"
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    raw = data.get("social_sources") or []
    out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for i, src in enumerate(raw):
        missing = _REQUIRED_KEYS - set(src)
        if missing:
            raise ValueError(f"social_sources entry #{i} missing keys: {sorted(missing)}")
        sid = src["id"]
        if sid in seen_ids:
            raise ValueError(f"social_sources has duplicate id {sid!r}")
        seen_ids.add(sid)
        if src["platform"] not in SOCIAL_PLATFORMS:
            raise ValueError(f"source {sid!r} bad platform {src['platform']!r}; "
                             f"expected one of {SOCIAL_PLATFORMS}")
        if src["language"] not in RAW_LANGUAGES:
            raise ValueError(f"source {sid!r} bad language {src['language']!r}; "
                             f"expected one of {RAW_LANGUAGES}")
        src.setdefault("notes", "")
        out.append(src)
    return out


def load_sources(enabled_only: bool = True) -> list[dict[str, Any]]:
    """All registered social sources (optionally only the enabled ones)."""
    srcs = _all_sources()
    return [s for s in srcs if s.get("enabled")] if enabled_only else list(srcs)


def get_source(source_id: str) -> dict[str, Any]:
    """One social source by id (regardless of enabled state). KeyError if unknown."""
    for s in _all_sources():
        if s["id"] == source_id:
            return s
    raise KeyError(f"unknown social source id {source_id!r}; "
                   f"known: {[s['id'] for s in _all_sources()]}")
