"""Reddit fetcher — recent submissions + their comments from a subreddit via PRAW
(read-only, imported lazily).

Lower political-signal density than X/YouTube but cheap and stable. Each submission
(title + selftext) and each top comment becomes a `SocialPost`. Needs
REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET / REDDIT_USER_AGENT in backend/.env.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Optional

from backend.common.config import settings
from ..schema import SocialPost, make_post_id
from .base import Fetcher

log = logging.getLogger("layer4.fetch.reddit")


class RedditFetcher(Fetcher):
    def fetch(self, since: Optional[datetime] = None) -> list[SocialPost]:
        cid = os.environ.get("REDDIT_CLIENT_ID")
        secret = os.environ.get("REDDIT_CLIENT_SECRET")
        ua = os.environ.get("REDDIT_USER_AGENT", "RED-Layer4-Social/0.1")
        if not (cid and secret):
            log.warning("REDDIT_CLIENT_ID/SECRET not set — skipping %s (0 items)", self.source_id)
            return []
        subreddit = self.source.get("subreddit")
        if not subreddit:
            log.warning("source %s has no subreddit — nothing to fetch", self.source_id)
            return []

        try:
            import praw  # lazy
        except ImportError:
            log.error("praw not installed — skipping %s", self.source_id)
            return []

        fcfg = settings()["layer4"]["fetch"]
        now = datetime.now(timezone.utc).isoformat()
        try:
            reddit = praw.Reddit(
                client_id=cid, client_secret=secret, user_agent=ua,
                check_for_async=False,
            )
            reddit.read_only = True
        except Exception as e:
            log.error("praw client init failed for %s: %s", self.source_id, e)
            return []

        posts: list[SocialPost] = []
        try:
            sub = reddit.subreddit(subreddit)
            n_sub = int(fcfg.get("reddit_max_submissions", 25))
            n_com = int(fcfg.get("reddit_max_comments", 25))
            for submission in sub.new(limit=n_sub):
                posts.extend(self._submission_and_comments(submission, n_com, now, since))
        except Exception as e:  # whole-source isolation
            log.error("reddit fetch failed for %s: %s", self.source_id, e)
        cap = int(fcfg.get("max_items_per_source", 50))
        log.info("%s: %d post(s) (capped at %d)", self.source_id, len(posts), cap)
        return posts[:cap]

    def _submission_and_comments(self, submission, n_com, now, since) -> list[SocialPost]:
        out: list[SocialPost] = []
        try:
            posted = datetime.fromtimestamp(
                getattr(submission, "created_utc", 0), tz=timezone.utc
            ).isoformat()
            text = f"{getattr(submission,'title','')}\n\n{getattr(submission,'selftext','')}".strip()
            out.append(self._post(
                source_id=f"sub:{submission.id}", text=text,
                author=str(getattr(submission, "author", "") or ""),
                posted_at=posted, engagement=int(getattr(submission, "score", 0) or 0),
                now=now, since=since,
            ))
            submission.comments.replace_more(limit=0)
            for c in submission.comments[:n_com]:
                try:
                    cposted = datetime.fromtimestamp(
                        getattr(c, "created_utc", 0), tz=timezone.utc
                    ).isoformat()
                    out.append(self._post(
                        source_id=f"com:{c.id}", text=getattr(c, "body", ""),
                        author=str(getattr(c, "author", "") or ""),
                        posted_at=cposted, engagement=int(getattr(c, "score", 0) or 0),
                        now=now, since=since,
                    ))
                except Exception as e:  # per-comment isolation
                    log.warning("skipping a comment on %s: %s", submission.id, e)
        except Exception as e:
            log.warning("skipping submission in %s: %s", self.source_id, e)
        return [p for p in out if p is not None]

    def _post(self, source_id, text, author, posted_at, engagement, now, since) -> Optional[SocialPost]:
        if not (text or "").strip():
            return None
        if since is not None and posted_at:
            try:
                if datetime.fromisoformat(posted_at) < since:
                    return None
            except ValueError:
                pass
        return SocialPost(
            id=make_post_id(self.platform, source_id),
            source_type=self.platform, source_id=source_id, source_name=self.source_name,
            raw_text=text, raw_language=self.language, fetched_at=now,
            posted_at=posted_at, author_handle=author or None, engagement_count=engagement,
        )
