"""YouTube fetcher — recent video metadata + top-level comments via the YouTube
Data API v3 (google-api-python-client, imported lazily).

Cheapest/most-stable social source, so it's built first. For each configured channel
it pulls the most recent uploads, then the top-level comments on each, mapping every
comment (and each video's title+description) to a `SocialPost`. `related_topic_tags`
is left empty here — topic classification of raw social text is the deferred sentiment
stage's job, not the fetcher's.

Quota note (RE-VERIFY at build time): YouTube Data API default is 10,000 units/day;
search.list costs 100 units, videos.list / commentThreads.list cost 1 unit each. We use
the cheap `playlistItems`/`videos`/`commentThreads` endpoints, not `search`, to stay
well inside quota. Needs YOUTUBE_API_KEY in backend/.env.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

from backend.common.config import settings
from ..schema import SocialPost, make_post_id
from .base import Fetcher

log = logging.getLogger("layer4.fetch.youtube")


class YouTubeFetcher(Fetcher):
    def fetch(self, since: Optional[datetime] = None) -> list[SocialPost]:
        api_key = os.environ.get("YOUTUBE_API_KEY")
        if not api_key:
            log.warning("YOUTUBE_API_KEY not set — skipping %s (0 items)", self.source_id)
            return []
        channel_id = self.source.get("channel_id")
        if not channel_id:
            log.warning("source %s has no channel_id — nothing to fetch", self.source_id)
            return []

        try:
            from googleapiclient.discovery import build  # lazy
        except ImportError:
            log.error("google-api-python-client not installed — skipping %s", self.source_id)
            return []

        fcfg = settings()["layer4"]["fetch"]
        now = datetime.now(timezone.utc).isoformat()
        try:
            yt = build("youtube", "v3", developerKey=api_key, cache_discovery=False)
        except Exception as e:
            log.error("youtube client build failed for %s: %s", self.source_id, e)
            return []

        posts: list[SocialPost] = []
        try:
            for vid in self._recent_video_ids(yt, channel_id, fcfg):
                posts.extend(self._video_and_comments(yt, vid, now, fcfg, since))
        except Exception as e:  # whole-source isolation — never sink the run
            log.error("youtube fetch failed for %s: %s", self.source_id, e)
        cap = int(fcfg.get("max_items_per_source", 50))
        log.info("%s: %d post(s) (capped at %d)", self.source_id, len(posts), cap)
        return posts[:cap]

    # -- helpers ---------------------------------------------------------- #

    def _recent_video_ids(self, yt, channel_id: str, fcfg: dict) -> list[str]:
        """Most recent uploads via the channel's 'uploads' playlist (cheap, 1 unit)."""
        ch = yt.channels().list(part="contentDetails", id=channel_id).execute()
        items = ch.get("items") or []
        if not items:
            log.warning("no channel found for %s (%s)", self.source_id, channel_id)
            return []
        uploads = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        n = int(fcfg.get("youtube_max_videos", 10))
        pl = yt.playlistItems().list(
            part="contentDetails", playlistId=uploads, maxResults=min(n, 50)
        ).execute()
        return [it["contentDetails"]["videoId"] for it in (pl.get("items") or [])][:n]

    def _video_and_comments(
        self, yt, video_id: str, now: str, fcfg: dict, since: Optional[datetime]
    ) -> list[SocialPost]:
        out: list[SocialPost] = []
        # 1) the video itself (title + description) as a post
        try:
            v = yt.videos().list(part="snippet,statistics", id=video_id).execute()
            vit = (v.get("items") or [None])[0]
            if vit:
                sn = vit["snippet"]
                stats = vit.get("statistics", {})
                text = f"{sn.get('title','')}\n\n{sn.get('description','')}".strip()
                out.append(self._post(
                    source_id=f"video:{video_id}", text=text,
                    author=sn.get("channelTitle"), posted_at=sn.get("publishedAt"),
                    engagement=int(stats.get("viewCount", 0) or 0), now=now, since=since,
                ))
        except Exception as e:
            log.warning("skipping video %s in %s: %s", video_id, self.source_id, e)
        # 2) top-level comments
        try:
            n = int(fcfg.get("youtube_max_comments", 50))
            ct = yt.commentThreads().list(
                part="snippet", videoId=video_id, maxResults=min(n, 100),
                order="relevance", textFormat="plainText",
            ).execute()
            for thread in (ct.get("items") or [])[:n]:
                try:
                    c = thread["snippet"]["topLevelComment"]["snippet"]
                    out.append(self._post(
                        source_id=f"comment:{thread['id']}",
                        text=c.get("textDisplay", ""),
                        author=c.get("authorDisplayName"),
                        posted_at=c.get("publishedAt"),
                        engagement=int(c.get("likeCount", 0) or 0), now=now, since=since,
                    ))
                except Exception as e:  # per-comment isolation
                    log.warning("skipping a comment on %s: %s", video_id, e)
        except Exception as e:
            # comments disabled on a video is common — log and move on
            log.info("no comments fetched for %s (%s): %s", video_id, self.source_id, e)
        return [p for p in out if p is not None]

    def _post(self, source_id, text, author, posted_at, engagement, now, since) -> Optional[SocialPost]:
        if not (text or "").strip():
            return None
        if since is not None and posted_at:
            try:
                if datetime.fromisoformat(posted_at.replace("Z", "+00:00")) < since:
                    return None
            except ValueError:
                pass
        return SocialPost(
            id=make_post_id(self.platform, source_id),
            source_type=self.platform, source_id=source_id, source_name=self.source_name,
            raw_text=text, raw_language=self.language, fetched_at=now,
            posted_at=posted_at, author_handle=author, engagement_count=engagement,
        )
