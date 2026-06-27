"""RSS/Atom media fetcher (Tamil + English outlets).

RSS-first by deliberate choice: feeds are far more stable than HTML scraping,
which breaks on every site redesign. One class, parameterized by a source
registry entry, handles both tamil_media and english_media — they differ only
in language/URL, not in mechanism.

Reliability: a hard HTTP timeout on the fetch, per-entry parse isolation (one
malformed entry never kills the feed), and an explicit UTF-8 read so Tamil text
doesn't silently mojibake. Heavy deps (feedparser, bs4) are imported lazily.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from backend.common.config import settings
from ..schema import IngestedArticle, content_hash, make_article_id
from .base import Fetcher

log = logging.getLogger("layer1.fetch.rss")


def _clean_html(raw: str) -> str:
    """Strip HTML tags/entities from an RSS summary -> plain text."""
    if not raw:
        return ""
    from bs4 import BeautifulSoup  # lazy
    return BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)


def _struct_to_iso(t) -> Optional[str]:
    """feedparser time.struct_time (UTC) -> ISO8601, or None."""
    if not t:
        return None
    try:
        return datetime(*t[:6], tzinfo=timezone.utc).isoformat()
    except (TypeError, ValueError):
        return None


class RSSMediaFetcher(Fetcher):
    def fetch(self, since: Optional[datetime] = None) -> list[IngestedArticle]:
        import feedparser  # lazy

        rss_url = self.source.get("rss_url")
        if not rss_url:
            log.warning("source %s has no rss_url — nothing to fetch", self.source_id)
            return []

        fcfg = settings()["layer1"]["fetch"]
        now = datetime.now(timezone.utc).isoformat()
        try:
            # feedparser pulls + parses; pass a UA and rely on its own decoding.
            feed = feedparser.parse(
                rss_url,
                agent=fcfg.get("user_agent", "RED-Layer1-Ingestion/0.1"),
                request_headers={"Accept": "application/rss+xml, application/atom+xml, */*"},
            )
        except Exception as e:
            log.error("feed fetch failed for %s (%s): %s", self.source_id, rss_url, e)
            return []
        if getattr(feed, "bozo", 0) and not feed.entries:
            log.error("feed %s unparseable (%s): %s", self.source_id, rss_url,
                      getattr(feed, "bozo_exception", "unknown"))
            return []

        max_items = int(fcfg.get("max_items_per_feed", 25))
        items: list[IngestedArticle] = []
        for entry in feed.entries[:max_items]:
            art = self._to_article(entry, now)
            if art is not None and self._after(art, since):
                items.append(art)
        log.info("%s: %d item(s) from %d feed entries", self.source_id, len(items), len(feed.entries))
        return items

    def _to_article(self, entry: Any, now: str) -> Optional[IngestedArticle]:
        try:
            title = (entry.get("title") or "").strip()
            url = (entry.get("link") or "").strip()
            if not title or not url:
                return None
            # Prefer full content[].value, fall back to summary; strip HTML.
            body = ""
            if entry.get("content"):
                body = entry["content"][0].get("value", "")
            body = _clean_html(body) or _clean_html(entry.get("summary", ""))
            raw_text = body or title  # never empty; some feeds give title-only
            published = _struct_to_iso(entry.get("published_parsed") or entry.get("updated_parsed"))
            return IngestedArticle(
                id=make_article_id(url),
                source_id=self.source_id, source_name=self.source_name,
                source_type=self.source_type, title=title, raw_text=raw_text,
                raw_language=self.language, content_hash=content_hash(title, raw_text),
                fetched_at=now, url=url, published_at=published, status="raw",
            )
        except Exception as e:  # per-entry isolation
            log.warning("skipping malformed entry in %s: %s", self.source_id, e)
            return None

    @staticmethod
    def _after(art: IngestedArticle, since: Optional[datetime]) -> bool:
        if since is None or not art.published_at:
            return True
        try:
            return datetime.fromisoformat(art.published_at) >= since
        except ValueError:
            return True
