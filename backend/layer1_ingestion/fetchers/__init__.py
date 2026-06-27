"""Fetchers — one concrete `Fetcher` per source category, all behind a common
interface so the pipeline doesn't care where an item came from."""
from __future__ import annotations

from typing import Any

from .base import Fetcher
from .manual_intel import ManualIntelFetcher
from .rss_media import RSSMediaFetcher
from .social import SocialFetcher


def fetcher_for(source: dict[str, Any]) -> Fetcher:
    """Pick the right fetcher for a source registry entry (by category)."""
    category = source.get("category")
    if category == "manual_field":
        return ManualIntelFetcher(source)
    if category in ("tamil_media", "english_media"):
        return RSSMediaFetcher(source)
    if category == "social":
        return SocialFetcher(source)
    raise ValueError(f"no fetcher for category {category!r} (source {source.get('id')!r})")


__all__ = ["Fetcher", "ManualIntelFetcher", "RSSMediaFetcher", "SocialFetcher", "fetcher_for"]
