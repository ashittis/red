"""Social fetcher — DEFERRED this phase (interface stub).

Twitter/X and YouTube ingestion is intentionally out of scope for now: both gate
and price API access in ways that change, and unofficial scraping is fragile and
a ToS risk. The interface exists so the pipeline already treats social as a first-
class category; flip a source to `enabled: true` and implement the matching branch
when the API path (X API tier, YouTube Data API key + quota) is settled.

Implementation notes for the later phase:
  - twitter_x   : official X API; track DMK/AIADMK/BJP/TVK handles + hashtags.
  - ktv_youtube : YouTube Data API; video titles/descriptions/top comments.
Both still flow through the SAME dedup -> translate -> enrich -> store pipeline.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from ..schema import IngestedArticle
from .base import Fetcher

log = logging.getLogger("layer1.fetch.social")


class SocialFetcher(Fetcher):
    def fetch(self, since: Optional[datetime] = None) -> list[IngestedArticle]:
        # Deferred by design — never raises, so an accidentally-enabled social
        # source degrades to "0 items" rather than crashing the whole run.
        log.warning(
            "social source %r is deferred (no live ingestion this phase) — "
            "settle X API tier / YouTube Data API access before enabling.",
            self.source_id,
        )
        return []
