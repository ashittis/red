"""The Fetcher contract every social platform implements.

Mirrors Layer 1's fetcher base exactly, except it returns `SocialPost`s instead of
`IngestedArticle`s. One method: `fetch(since)` -> a list of raw `SocialPost`s.
Concrete fetchers MUST isolate their own per-item parse errors and never raise for
one bad entry.
"""
from __future__ import annotations

import abc
from datetime import datetime
from typing import Any, Optional

from ..schema import SocialPost


class Fetcher(abc.ABC):
    """Abstract social-source fetcher. Construct with a social_sources registry dict."""

    def __init__(self, source: dict[str, Any]):
        self.source = source
        self.source_id: str = source["id"]
        self.source_name: str = source["name"]
        self.platform: str = source["platform"]      # youtube | x | reddit
        self.language: str = source.get("language", "mixed")

    @abc.abstractmethod
    def fetch(self, since: Optional[datetime] = None) -> list[SocialPost]:
        """Return raw posts (optionally only those posted after `since`).
        Per-item errors must be isolated; never raise for one bad entry."""
        raise NotImplementedError
