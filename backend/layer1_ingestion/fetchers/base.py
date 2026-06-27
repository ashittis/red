"""The Fetcher contract every source category implements.

One method: `fetch(since)` -> a list of raw `IngestedArticle`s (status="raw",
no translation/enrichment yet). `since` lets the pipeline ask for "only what's
new since the last run" instead of re-pulling everything. Concrete fetchers must
isolate their own per-item parse errors and never raise for one bad entry.
"""
from __future__ import annotations

import abc
from datetime import datetime
from typing import Any, Optional

from ..schema import IngestedArticle


class Fetcher(abc.ABC):
    """Abstract source fetcher. Construct with a source-registry dict."""

    def __init__(self, source: dict[str, Any]):
        self.source = source
        self.source_id: str = source["id"]
        self.source_name: str = source["name"]
        self.source_type: str = source.get("source_type", "media")
        self.language: str = source.get("language", "en")

    @abc.abstractmethod
    def fetch(self, since: Optional[datetime] = None) -> list[IngestedArticle]:
        """Return raw items (optionally only those published after `since`)."""
        raise NotImplementedError
