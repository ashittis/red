"""Layer 4 fetchers — one concrete `Fetcher` per platform, behind a common
interface so the pipeline doesn't care where a post came from."""
from __future__ import annotations

from typing import Any

from .base import Fetcher
from .reddit_fetcher import RedditFetcher
from .x_fetcher import XFetcher
from .youtube_fetcher import YouTubeFetcher


def fetcher_for(source: dict[str, Any]) -> Fetcher:
    """Pick the right fetcher for a social-source registry entry (by platform)."""
    platform = source.get("platform")
    if platform == "youtube":
        return YouTubeFetcher(source)
    if platform == "reddit":
        return RedditFetcher(source)
    if platform == "x":
        return XFetcher(source)
    raise ValueError(f"no fetcher for platform {platform!r} (source {source.get('id')!r})")


__all__ = ["Fetcher", "YouTubeFetcher", "RedditFetcher", "XFetcher", "fetcher_for"]
