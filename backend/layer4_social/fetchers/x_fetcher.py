"""X / Twitter fetcher — official PAY-PER-USE recent search (read-only), with a hard
cost circuit-breaker.

X reads are charged (~$0.005/read). A bug that loops could run up a real bill, so the
breaker is MANDATORY and built before the first real fetch:

  * cumulative reads this billing-month are tracked in social.db (`x_read_counter`),
  * `within_budget()` is a pure function (unit-tested offline),
  * `fetch()` refuses — logs and returns [] — the moment the ceiling is reached, and
    re-checks after every page so it stops mid-run, not just at the start.

Start `layer4.x.monthly_read_ceiling` LOW, confirm the breaker halts, THEN raise it to
the budgeted figure. Needs X_BEARER_TOKEN in backend/.env. The client (tweepy) is
imported lazily; the breaker logic does not depend on it.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Optional

from backend.common.config import settings
from .. import store
from ..schema import SocialPost, make_post_id
from .base import Fetcher

log = logging.getLogger("layer4.fetch.x")


def within_budget(reads_so_far: int, ceiling: int) -> bool:
    """Pure breaker decision: True iff another page may be read this period.
    A non-positive ceiling means 'no budget' -> always blocked (fail-safe)."""
    if ceiling <= 0:
        return False
    return reads_so_far < ceiling


def billing_period(now: Optional[datetime] = None) -> str:
    """The 'YYYY-MM' key X reads are tallied under."""
    now = now or datetime.now(timezone.utc)
    return now.strftime("%Y-%m")


class XFetcher(Fetcher):
    def fetch(self, since: Optional[datetime] = None) -> list[SocialPost]:
        token = os.environ.get("X_BEARER_TOKEN")
        if not token:
            log.warning("X_BEARER_TOKEN not set — skipping %s (0 items)", self.source_id)
            return []
        queries = self.source.get("queries") or []
        if not queries:
            log.warning("source %s has no queries — nothing to fetch", self.source_id)
            return []

        xcfg = settings()["layer4"]["x"]
        ceiling = int(xcfg.get("monthly_read_ceiling", 0))
        period = billing_period()

        conn = store.connect()
        try:
            store.init_db(conn)
            reads = store.get_period_reads(conn, period)
            if not within_budget(reads, ceiling):
                log.warning(
                    "X circuit-breaker OPEN for %s: %d/%d reads this period (%s) — refusing fetch",
                    self.source_id, reads, ceiling, period,
                )
                return []

            try:
                import tweepy  # lazy
            except ImportError:
                log.error("tweepy not installed — skipping %s", self.source_id)
                return []
            try:
                client = tweepy.Client(bearer_token=token)
            except Exception as e:
                log.error("tweepy client init failed for %s: %s", self.source_id, e)
                return []

            return self._search_within_budget(client, queries, xcfg, conn, period, ceiling, since)
        finally:
            conn.close()

    def _search_within_budget(
        self, client, queries, xcfg, conn, period, ceiling, since
    ) -> list[SocialPost]:
        now = datetime.now(timezone.utc).isoformat()
        page_size = int(xcfg.get("max_results_per_query", 100))
        q = " OR ".join(queries) + " -is:retweet"
        posts: list[SocialPost] = []
        for query in [q]:  # single OR-joined query; loop keeps the breaker re-check uniform
            reads = store.get_period_reads(conn, period)
            if not within_budget(reads, ceiling):
                log.warning("X breaker tripped mid-run for %s at %d/%d reads", self.source_id, reads, ceiling)
                break
            try:
                resp = client.search_recent_tweets(
                    query=query, max_results=min(page_size, 100),
                    tweet_fields=["created_at", "public_metrics", "lang", "author_id"],
                )
            except Exception as e:
                log.error("x search failed for %s: %s", self.source_id, e)
                break
            data = getattr(resp, "data", None) or []
            # Charge the reads actually returned, then persist the tally.
            store.incr_reads(conn, period, len(data))
            for tw in data:
                p = self._to_post(tw, now, since)
                if p is not None:
                    posts.append(p)
        cap = int(settings()["layer4"]["fetch"].get("max_items_per_source", 50))
        log.info("%s: %d post(s) (capped at %d)", self.source_id, len(posts), cap)
        return posts[:cap]

    def _to_post(self, tw, now: str, since) -> Optional[SocialPost]:
        try:
            text = getattr(tw, "text", "") or ""
            if not text.strip():
                return None
            created = getattr(tw, "created_at", None)
            posted_at = created.isoformat() if created else None
            if since is not None and created and created < since:
                return None
            metrics = getattr(tw, "public_metrics", None) or {}
            engagement = int(metrics.get("like_count", 0) or 0)
            lang = getattr(tw, "lang", None)
            raw_language = lang if lang in ("ta", "en") else self.language
            return SocialPost(
                id=make_post_id(self.platform, str(tw.id)),
                source_type=self.platform, source_id=str(tw.id), source_name=self.source_name,
                raw_text=text, raw_language=raw_language, fetched_at=now,
                posted_at=posted_at, author_handle=str(getattr(tw, "author_id", "") or "") or None,
                engagement_count=engagement,
            )
        except Exception as e:  # per-tweet isolation
            log.warning("skipping a tweet in %s: %s", self.source_id, e)
            return None
